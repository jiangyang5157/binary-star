"""FastAPI dashboard server for BinaryStar session visualization."""
import base64
import json
import os
import secrets
import sys
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi import FastAPI, Query, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response, FileResponse
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp
import time
from src.dashboard.api.sessions import router as sessions_router
from src.dashboard.api.audits import router as audits_router
from src.dashboard.api.session_run import router as session_run_router
from src.dashboard.api.sniper_run import router as sniper_run_router
from src.dashboard.api.backtest import router as backtest_router
from src.dashboard.api.tools import router as tools_router
from src.dashboard.api.v2 import router as v2_router

app = FastAPI(title="BinaryStar Dashboard", version="2.0")

# ── Security Headers Middleware ─────────────────────────────────────────
class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Sets security headers on every response."""
    async def dispatch(self, request: Request, call_next: ASGIApp) -> Response:
        resp = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["X-XSS-Protection"] = "1; mode=block"
        resp.headers["Referrer-Policy"] = "same-origin"
        # Restrictive CSP — inline styles permitted for dashboard rendering
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "img-src 'self' data: blob:; "
            "font-src 'self' data:; "
            "connect-src 'self'; "
            "form-action 'self'; "
            "frame-ancestors 'none';"
        )
        return resp

app.add_middleware(SecurityHeadersMiddleware)

# ── Rate Limiter ────────────────────────────────────────────────────────
class RateLimitMiddleware(BaseHTTPMiddleware):
    """Simple in-memory rate limiter: 500 requests/min per client IP.

    Respects X-Forwarded-For for reverse-proxy deployments. Stale client
    entries are pruned on each request to prevent unbounded memory growth.
    """
    def __init__(self, app: ASGIApp, max_requests: int = 120, window_seconds: int = 60):
        super().__init__(app)
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._clients: dict[str, list[float]] = {}
        self._prune_counter: int = 0

    def _resolve_client_ip(self, request: Request) -> str:
        """Extract real client IP, preferring X-Forwarded-For when present."""
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            # Take the leftmost (original client) IP
            return forwarded.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    async def dispatch(self, request: Request, call_next: ASGIApp) -> Response:
        # Skip rate limiting for static files
        if request.url.path.startswith("/static/"):
            return await call_next(request)

        client_ip = self._resolve_client_ip(request)
        now = time.time()
        window_start = now - self.window_seconds

        if client_ip in self._clients:
            self._clients[client_ip] = [t for t in self._clients[client_ip] if t > window_start]
        else:
            self._clients[client_ip] = []

        if len(self._clients[client_ip]) >= self.max_requests:
            return Response("Rate limit exceeded — try again shortly", status_code=429, media_type="text/plain")

        self._clients[client_ip].append(now)

        # Periodic prune: purge clients with no recent activity every 1000 requests
        self._prune_counter += 1
        if self._prune_counter >= 1000:
            self._prune_counter = 0
            self._clients = {
                ip: stamps for ip, stamps in self._clients.items()
                if stamps and stamps[-1] > window_start
            }

        return await call_next(request)

app.add_middleware(RateLimitMiddleware, max_requests=500, window_seconds=60)


# ── Shared-token auth (single operator) ─────────────────────────────────
# Set DASHBOARD_TOKEN to require HTTP Basic auth on every request. Leave it
# unset for local-only use: the server then has no password at all.
_REALM = 'Basic realm="BinaryStar"'


def _expected_token() -> str:
    return os.environ.get("DASHBOARD_TOKEN", "").strip()


class TokenAuthMiddleware(BaseHTTPMiddleware):
    """HTTP Basic gate for a single shared password (no user accounts)."""

    async def dispatch(self, request: Request, call_next: ASGIApp) -> Response:
        expected = _expected_token()
        if not expected:
            return await call_next(request)

        header = request.headers.get("authorization", "")
        if header[:6].lower() == "basic ":
            try:
                decoded = base64.b64decode(header[6:]).decode("utf-8")
                _, _, password = decoded.partition(":")
                if secrets.compare_digest(password, expected):
                    return await call_next(request)
            except (ValueError, UnicodeDecodeError):
                pass

        return Response(
            "Unauthorized",
            status_code=401,
            headers={"WWW-Authenticate": _REALM},
        )


app.add_middleware(TokenAuthMiddleware)

static_dir = Path(__file__).parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# Mount only chart image subdirectories (not raw session/audit data)
_data_root = os.environ.get("BINARY_STAR_DATA_ROOT", "data/prod")
klines_dir = PROJECT_ROOT / _data_root / "klines"

# Dynamic klines route — serves chart images without requiring the directory
# to exist at server startup (survives delete + recreate while running).
@app.api_route("/klines/{filepath:path}", methods=["GET", "HEAD"])
async def serve_klines(filepath: str, request: Request):
    klines_file = klines_dir / filepath
    # Path traversal guard: ensure resolved path is inside klines_dir
    try:
        resolved = klines_file.resolve()
        resolved.relative_to(klines_dir.resolve())
    except (ValueError, RuntimeError):
        return Response("Not Found", status_code=404)
    import anyio
    if not await anyio.to_thread.run_sync(resolved.is_file):
        return Response("Not Found", status_code=404)

    # Conditional GET — return 304 if file hasn't changed
    if_modified_since = request.headers.get("if-modified-since")
    if if_modified_since:
        try:
            from email.utils import parsedate_to_datetime
            since = parsedate_to_datetime(if_modified_since).timestamp()
            mtime = await anyio.to_thread.run_sync(lambda: resolved.stat().st_mtime)
            if mtime <= since:
                return Response(status_code=304)
        except Exception:
            pass

    return FileResponse(str(resolved))

html_dir = PROJECT_ROOT / _data_root / "html"
if html_dir.exists():
    app.mount("/html", StaticFiles(directory=str(html_dir)), name="html")

app.include_router(sessions_router)
app.include_router(audits_router)
app.include_router(session_run_router)
app.include_router(sniper_run_router)
app.include_router(backtest_router)
app.include_router(tools_router)
app.include_router(v2_router)


TEMPLATES_DIR = Path(__file__).parent / "templates"
_jinja_env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)), autoescape=True)




def _server_data_root() -> str:
    """Return the server's effective data root (from env or default)."""
    return os.environ.get("BINARY_STAR_DATA_ROOT", "data/prod")


def render_template(name: str, **kwargs) -> HTMLResponse:
    """Render a Jinja2 template with server data_root always injected."""
    template = _jinja_env.get_template(name)
    kwargs.setdefault("data_root", _server_data_root())
    return HTMLResponse(template.render(**kwargs))


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def index():
    return RedirectResponse(url="/performance")


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    """Serve favicon to prevent browser 404s."""
    return FileResponse(str(static_dir / "favicon.svg"), media_type="image/svg+xml")


@app.get("/performance", response_class=HTMLResponse, summary="Performance Dashboard", tags=["Pages"])
def performance():
    return render_template("index.html")


@app.get("/live", response_class=HTMLResponse, summary="Live Sessions", tags=["Pages"])
def live_view(user: str = Query(None), data_root: str = Query("")):
    return render_template("live.html")


@app.get("/development", response_class=HTMLResponse, summary="Development Dashboard", tags=["Pages"])
def development_view(user: str = Query(None), data_root: str = Query("")):
    return render_template("development.html")


@app.get("/v2", response_class=HTMLResponse, summary="Dashboard v2 (preview)", tags=["Pages"])
def dashboard_v2():
    """Redesigned dashboard (sidebar shell). Served alongside the legacy pages."""
    return render_template("v2/overview.html")


@app.get("/v2/live", response_class=HTMLResponse, summary="Dashboard v2 Live", tags=["Pages"])
def dashboard_v2_live():
    return render_template("v2/live.html")


@app.get("/v2/decisions", response_class=HTMLResponse, summary="Dashboard v2 Decisions", tags=["Pages"])
def dashboard_v2_decisions():
    return render_template("v2/decisions.html")


@app.get("/v2/decisions/{filename}", response_class=HTMLResponse, summary="Dashboard v2 Decision detail", tags=["Pages"])
def dashboard_v2_decision(filename: str):
    return render_template("v2/decision.html", filename=filename)


@app.get("/v2/performance", response_class=HTMLResponse, summary="Dashboard v2 Performance", tags=["Pages"])
def dashboard_v2_performance():
    return render_template("v2/performance.html")


@app.get("/v2/tools", response_class=HTMLResponse, summary="Dashboard v2 Tools", tags=["Pages"])
def dashboard_v2_tools():
    return render_template("v2/tools.html")


@app.get("/v2/run", response_class=HTMLResponse, summary="Dashboard v2 Run", tags=["Pages"])
def dashboard_v2_run():
    return render_template("v2/run.html")


@app.get("/audits/{filename}", response_class=HTMLResponse, summary="Audit Detail", tags=["Pages"])
def audit_view(filename: str):
    return render_template("audit.html")


@app.get("/sessions/{filename}", response_class=HTMLResponse, summary="Session Detail", tags=["Pages"])
def session_view(filename: str):
    return render_template("session.html")


def main():
    import argparse
    import uvicorn

    parser = argparse.ArgumentParser(description="BinaryStar Dashboard")
    parser.add_argument("-p", "--data-root", required=True,
                        help="Data directory root (e.g. data/prod)")
    parser.add_argument("--port", type=int, default=8080,
                        help="Server port (default: 8080)")
    parser.add_argument("--host", default="127.0.0.1",
                        help="Server host (default: 127.0.0.1)")
    args = parser.parse_args()

    # Validate data root exists before starting
    from pathlib import Path
    data_root_path = Path(args.data_root)
    if not data_root_path.is_dir():
        print(f"Error: data root not found: {args.data_root}", file=sys.stderr)
        sys.exit(1)

    # Use env var so uvicorn reload subprocess inherits the value
    os.environ["BINARY_STAR_DATA_ROOT"] = args.data_root

    print(f"Dashboard: data_root = {args.data_root}  ({data_root_path.resolve()})")
    print(f"Dashboard: http://{args.host}:{args.port}")
    uvicorn.run("src.dashboard.server:app", host=args.host, port=args.port,
                reload=True, reload_excludes=["data", "*.log", "*.png", "*.json"])


if __name__ == "__main__":
    main()
