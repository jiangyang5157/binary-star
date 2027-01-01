"""FastAPI dashboard server for BinaryStar session visualization."""
import base64
from contextlib import asynccontextmanager
import os
import secrets
import sys
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv
load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response, FileResponse
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp
import time
from src.dashboard.api.tools import router as tools_router
from src.dashboard.api.logs import router as logs_router
from src.dashboard.api.dashboard import router as dashboard_router
from src.utils.path_utils import data_root_rel
from src.utils.run_log import log_event, new_id

def _stop_all_loops() -> None:
    """停掉各 symbol 的 LiveLoop（含 live 与 paper；不自动平仓，OCO/SL/TP 留在交易所）。"""
    try:
        from src.execution.live_loop import live_status, paper_status, stop_live
        stopped: set[str] = set()
        for status_fn in (live_status, paper_status):
            try:
                sessions = status_fn() or {}
            except Exception:  # noqa: BLE001
                continue
            for _sym, _st in sessions.items():
                if _sym in stopped:
                    continue
                if isinstance(_st, dict) and (_st.get("running") or _st.get("stopping")):
                    stopped.add(_sym)
                    try:
                        stop_live(_sym)
                    except Exception:  # noqa: BLE001
                        pass
    except Exception:  # noqa: BLE001 - 退出路径绝不抛
        pass


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    if not os.environ.get("PYTEST_CURRENT_TEST"):
        try:
            from src.pipeline.llm_strategy.otoco_submit import ensure_otoco_monitor
            ensure_otoco_monitor()
        except Exception:  # noqa: BLE001
            pass
    try:
        yield
    finally:
        _stop_all_loops()


app = FastAPI(title="BinaryStar Dashboard", version="2.0", lifespan=_lifespan)

# ── Security Headers Middleware (pure ASGI) ─────────────────────────────
# Pure ASGI on purpose: BaseHTTPMiddleware wraps the response body, which
# stalls streaming responses (SSE) until the stream ends — and at shutdown
# that shows up as a hung server.
_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "X-XSS-Protection": "1; mode=block",
    "Referrer-Policy": "same-origin",
    "Content-Security-Policy": (
        "default-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; "
        "img-src 'self' data: blob:; "
        "font-src 'self' data:; "
        "connect-src 'self'; "
        "form-action 'self'; "
        "frame-ancestors 'none';"
    ),
}


class SecurityHeadersMiddleware:
    """Sets security headers on every HTTP response."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in _SECURITY_HEADERS.items():
                    headers[name] = value
            await send(message)

        await self.app(scope, receive, send_with_headers)


# Registered below after auth/CSRF so Starlette LIFO places SecurityHeaders outermost.

# ── Rate Limiter ────────────────────────────────────────────────────────
class RateLimitMiddleware:
    """Simple in-memory rate limiter: 500 requests/min per client IP.

    Respects X-Forwarded-For for reverse-proxy deployments. Stale client
    entries are pruned on each request to prevent unbounded memory growth.
    """

    def __init__(self, app: ASGIApp, max_requests: int = 120, window_seconds: int = 60):
        self.app = app
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._clients: dict[str, list[float]] = {}
        self._prune_counter: int = 0

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Skip rate limiting for static files
        if scope.get("path", "").startswith("/static/"):
            await self.app(scope, receive, send)
            return

        client = scope.get("client")
        peer_ip = client[0] if client else "unknown"
        trusted = {
            ip.strip()
            for ip in os.environ.get("DASHBOARD_TRUSTED_PROXIES", "127.0.0.1,::1").split(",")
            if ip.strip()
        }
        headers = Headers(scope=scope)
        forwarded = headers.get("X-Forwarded-For") if peer_ip in trusted else None
        if forwarded:
            client_ip = forwarded.split(",")[0].strip() or peer_ip
        else:
            client_ip = peer_ip

        now = time.time()
        window_start = now - self.window_seconds

        stamps = self._clients.get(client_ip, [])
        stamps = [t for t in stamps if t > window_start]
        self._clients[client_ip] = stamps

        if len(stamps) >= self.max_requests:
            response = Response(
                "Rate limit exceeded — try again shortly",
                status_code=429,
                media_type="text/plain",
            )
            await response(scope, receive, send)
            return

        stamps.append(now)

        # Periodic prune: purge clients with no recent activity every 1000 requests
        self._prune_counter += 1
        if self._prune_counter >= 1000:
            self._prune_counter = 0
            self._clients = {
                ip: stamps for ip, stamps in self._clients.items()
                if stamps and stamps[-1] > window_start
            }

        await self.app(scope, receive, send)

# Registered below after auth/CSRF so Starlette LIFO runs RateLimit before TokenAuth.


# ── Shared-token auth (single operator) ─────────────────────────────────
# Set DASHBOARD_TOKEN to require HTTP Basic auth on every request. Leave it
# unset for local-only use: the server then has no password at all.
_REALM = 'Basic realm="BinaryStar"'


def _expected_token() -> str:
    return os.environ.get("DASHBOARD_TOKEN", "").strip()


class TokenAuthMiddleware:
    """HTTP Basic gate for a single shared password (no user accounts)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        expected = _expected_token()
        if not expected:
            await self.app(scope, receive, send)
            return

        header = Headers(scope=scope).get("authorization", "")
        if header[:6].lower() == "basic ":
            try:
                decoded = base64.b64decode(header[6:]).decode("utf-8")
                _, _, password = decoded.partition(":")
                if secrets.compare_digest(password.encode("utf-8"), expected.encode("utf-8")):
                    await self.app(scope, receive, send)
                    return
            except (ValueError, UnicodeDecodeError):
                pass

        response = Response(
            "Unauthorized",
            status_code=401,
            headers={"WWW-Authenticate": _REALM},
        )
        await response(scope, receive, send)

# Registered below in explicit LIFO order (inner -> outer).


# ── Cross-site request guard (mutating endpoints) ───────────────────────
_MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


class SameOriginMiddleware:
    """Block cross-site browser POST/PUT/PATCH/DELETE requests (CSRF defense).

    Same-origin browser calls and non-browser callers (curl / TestClient) pass.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope.get("method", "").upper() not in _MUTATING_METHODS:
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        sec_fetch = headers.get("sec-fetch-site", "").strip().lower()
        if sec_fetch and sec_fetch not in ("same-origin", "none"):
            response = Response("Forbidden: cross-site request blocked", status_code=403, media_type="text/plain")
            await response(scope, receive, send)
            return

        host = headers.get("host", "").strip().lower()
        origin = headers.get("origin", "").strip()
        if origin:
            origin_host = urlparse(origin).netloc.lower()
            if not origin_host or not host or origin_host != host:
                response = Response("Forbidden: origin mismatch", status_code=403, media_type="text/plain")
                await response(scope, receive, send)
                return
        else:
            referer = headers.get("referer", "").strip()
            if referer:
                ref_host = urlparse(referer).netloc.lower()
                if not ref_host or not host or ref_host != host:
                    response = Response("Forbidden: referer mismatch", status_code=403, media_type="text/plain")
                    await response(scope, receive, send)
                    return

        await self.app(scope, receive, send)


# Starlette add_middleware runs in LIFO order (last registered = outermost):
# Execution order: log_api_flow -> SecurityHeaders -> RateLimit -> TokenAuth -> SameOrigin -> routes.
app.add_middleware(SameOriginMiddleware)
app.add_middleware(TokenAuthMiddleware)
app.add_middleware(RateLimitMiddleware, max_requests=500, window_seconds=60)
app.add_middleware(SecurityHeadersMiddleware)

static_dir = Path(__file__).parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

app.include_router(logs_router)
app.include_router(tools_router)
app.include_router(dashboard_router)


_QUIET_GET_PATHS = frozenset({
    "/api/live",
    "/api/live/preflight",
    "/api/audits",
    "/api/performance",
    "/api/meta",
    "/api/bindings",
})
_SLOW_REQUEST_MS = 2000


@app.middleware("http")
async def log_api_flow(request: Request, call_next):
    """Log /api flows (excluding high-frequency 2xx read GETs, /api/logs, /api/stream).

    High-frequency read GETs are still logged when ``status >= 400`` or slow
    (``elapsed_ms >= 2000``). Secrets/body are never logged; only path/method/status/timing.
    """
    path = request.url.path
    if (not path.startswith("/api/") or path.startswith("/api/logs")
            or path.startswith("/api/stream")):
        return await call_next(request)
    rid = new_id("req")
    request.state.request_id = rid
    t0 = time.monotonic()
    try:
        resp = await call_next(request)
    except Exception as exc:  # noqa: BLE001
        log_event("dashboard", "request", level="error", request_id=rid, flow_id=rid,
                  method=request.method, path=path, elapsed_ms=int((time.monotonic() - t0) * 1000),
                  error=(type(exc).__name__ + ": " + str(exc))[:300])
        raise
    elapsed = int((time.monotonic() - t0) * 1000)
    resp.headers["X-Request-ID"] = rid
    is_quiet = (
        request.method == "GET"
        and path in _QUIET_GET_PATHS
        and resp.status_code < 400
        and elapsed < _SLOW_REQUEST_MS
    )
    if not is_quiet:
        level = "error" if resp.status_code >= 500 else "warn" if resp.status_code >= 400 else "info"
        log_event("dashboard", "request", level=level, request_id=rid, flow_id=rid,
                  method=request.method, path=path, status=resp.status_code, elapsed_ms=elapsed)
    return resp


TEMPLATES_DIR = Path(__file__).parent / "templates"
_jinja_env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)), autoescape=True)


def static_url(filename: str) -> str:
    """Return ``/static/<filename>?v=<mtime>`` for automatic cache-busting."""
    rel = str(filename).lstrip("/")
    try:
        ver = int((static_dir / rel).stat().st_mtime)
    except OSError:
        ver = 0
    return f"/static/{rel}?v={ver}"


_jinja_env.globals["static_url"] = static_url




def _server_data_root() -> str:
    """Return the server's effective data root (from env or default)."""
    return data_root_rel()


def _server_timeframe_meta() -> tuple[str, str, str, str]:
    """Return (profile_id, 'micro/macro', micro, macro) for the server's active timeframe profile."""
    try:
        from src.pipeline import profile as _profile
        from src.pipeline.data import load_system_config
        prof = _profile.active_profile(load_system_config())
        pid = str(prof.get("id") or "")
        micro = str(prof.get("micro") or "")
        macro = str(prof.get("macro") or "")
        return pid, (f"{micro}/{macro}" if (micro and macro) else pid), micro, macro
    except Exception:  # noqa: BLE001
        return "", "", "", ""


def render_template(name: str, **kwargs) -> HTMLResponse:
    """Render a Jinja2 template with server data_root and timeframe badge injected."""
    template = _jinja_env.get_template(name)
    kwargs.setdefault("data_root", _server_data_root())
    prof_id, tf_label, micro, macro = _server_timeframe_meta()
    kwargs.setdefault("timeframe_profile", prof_id)
    kwargs.setdefault("timeframe_label", tf_label)
    kwargs.setdefault("timeframe_micro", micro or "15m")
    kwargs.setdefault("timeframe_macro", macro or "1h")
    kwargs.setdefault("forecast_long_label", "96h" if macro in ("4h", "1d") else "72h")
    return HTMLResponse(template.render(**kwargs))


@app.get("/", include_in_schema=False)
def root_redirect():
    """Dashboard lives at /overview."""
    return RedirectResponse(url="/overview", status_code=307)


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    """Serve favicon to prevent browser 404s."""
    return FileResponse(str(static_dir / "favicon.svg"), media_type="image/svg+xml")


@app.get("/overview", response_class=HTMLResponse, summary="Overview", tags=["Dashboard Pages"])
def overview_view():
    return render_template("overview.html")


@app.get("/live", response_class=HTMLResponse, summary="Live", tags=["Dashboard Pages"])
def live_view():
    return render_template("live.html")


@app.get("/decisions", response_class=HTMLResponse, summary="Decisions", tags=["Dashboard Pages"])
def decisions_view():
    return render_template("decisions.html")


@app.get("/decisions/{filename}", include_in_schema=False)
def decision_view(filename: str):
    return RedirectResponse(url="/decisions", status_code=307)


@app.get("/audits", response_class=HTMLResponse, summary="Audits", tags=["Dashboard Pages"])
def audits_view():
    return render_template("audits.html")


@app.get("/performance", response_class=HTMLResponse, summary="Performance", tags=["Dashboard Pages"])
def performance_view():
    return render_template("performance.html")


@app.get("/data", response_class=HTMLResponse, summary="Data", tags=["Dashboard Pages"])
def data_view():
    return render_template("data.html")


@app.get("/logs", response_class=HTMLResponse, summary="Logs", tags=["Dashboard Pages"])
def logs_view():
    return render_template("logs.html")


@app.get("/tools", response_class=HTMLResponse, summary="Tools", tags=["Pages"])
def tools_view():
    return render_template("tools.html")


@app.get("/run", include_in_schema=False)
def run_view():
    return RedirectResponse(url="/overview", status_code=307)



# uvicorn --reload 默认监听项目内**所有 *.py**；跑长任务（计算/审计/进化）时，任何 .py 变更
# 都会触发自动重启并杀掉在跑的子任务。默认排除 tests/docs/scripts/mock/backtest（只有源码 .py 才
# 会触发重载）；要「完全零自动重启」用 --no-reload（跑长任务时推荐）。
RELOAD_EXCLUDES = ["data", "mock", "backtest", "tests", "docs", "scripts", "*.log", "*.png", "*.json"]


def uvicorn_kwargs(no_reload: bool = False) -> dict:
    """uvicorn.run 的 reload 选项（--no-reload 彻底关闭自动重载）。"""
    return {"reload": not no_reload, "reload_excludes": list(RELOAD_EXCLUDES)}


def main():
    import argparse
    import uvicorn

    parser = argparse.ArgumentParser(description="BinaryStar Dashboard")
    parser.add_argument("-p", "--data-root", default=None,
                        help="Data directory root (default: DATA_ROOT env / system.yaml data.root)")
    parser.add_argument("--timeframe", "--profile", dest="timeframe", default=None,
                        help="Timeframe Profile (default: TIMEFRAME_PROFILE env / system.yaml data.profile)")
    parser.add_argument("--port", type=int, default=8080,
                        help="Server port (default: 8080)")
    parser.add_argument("--host", default="127.0.0.1",
                        help="Server host (default: 127.0.0.1)")
    parser.add_argument("--no-reload", action="store_true",
                        help="关闭 uvicorn 自动重载（跑长任务时推荐：改 .py 不会重启服务/杀掉在跑的任务）")
    args = parser.parse_args()

    # CLI switch args → env (TIMEFRAME_PROFILE / DATA_ROOT)；默认 system.yaml data.root/profile
    from src.utils.env_switch import apply_switch_args, set_data_root
    from src.pipeline import profile as _profile

    try:
        apply_switch_args(args)
        # If --timeframe was explicitly passed without --data-root, ensure an inherited shell
        # DATA_ROOT from a different timeframe does not silently hijack this server process.
        if args.timeframe and not args.data_root:
            set_data_root(_profile.default_data_root(args.timeframe))
    except Exception as e:  # noqa: BLE001
        parser.error(f"timeframe/data-root 无效: {e}")

    from pathlib import Path

    from src.utils.path_utils import data_root_rel

    data_root = args.data_root or data_root_rel()
    data_root_path = Path(data_root)
    if not data_root_path.is_absolute():
        data_root_path = PROJECT_ROOT / data_root_path
    data_root_path.mkdir(parents=True, exist_ok=True)

    # Use env var so uvicorn reload subprocess inherits the value（新名 DATA_ROOT）
    set_data_root(str(data_root))

    print(f"Dashboard: data_root = {data_root}  ({data_root_path.resolve()})")
    try:
        from src.utils.run_log import log_event
        from src.utils.versioning import get_git_commit, get_project_version
        log_event("server", "start", version=get_project_version(), commit=get_git_commit(),
                  data_root=str(data_root), port=args.port)
    except Exception:  # noqa: BLE001
        pass
    print(f"Dashboard: http://{args.host}:{args.port}")

    # ``timeout_graceful_shutdown`` 是兜底（SSE 正常会因 request_shutdown 立即结束；
    # 优雅关闭所有 Live/Paper loops 已统一放在 FastAPI ``_lifespan``，在 --reload /
    # --no-reload / 直接 uvicorn 下均生效）。
    try:
        uvicorn.run("src.dashboard.server:app", host=args.host, port=args.port,
                    timeout_graceful_shutdown=2, **uvicorn_kwargs(args.no_reload))
    except KeyboardInterrupt:
        # uvicorn 0.49 的 capture_signals 在优雅关闭后会把捕获的 SIGINT 重新 raise → Python 3.14 的
        # asyncio.run 把它转成 KeyboardInterrupt；此时服务其实已正常退出（日志有
        # "Application shutdown complete / Finished server process"），这里吞掉即可，
        # 避免 Ctrl-C 后多出一段**假 traceback**（不是错误，不影响数据/任务）。
        pass


if __name__ == "__main__":
    main()
