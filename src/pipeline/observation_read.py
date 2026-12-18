"""Step 3 — observation_read：LLM、strategy-agnostic 的方向/情景/风险 Read（非权威；不产 order）。

- 输入：Step2 Observation（source of truth）+ macro/micro 两张 overlay PNG（runtime；不落盘）+ 元信息；
- 输出：严格 schema 的 read（bias/horizon/confidence 0–1/scenario/summary/timeframe_alignment/
  key_levels/risks/evidence/caveats）；**无 order/action/size/entry/SL/TP/pending 字段**；
- 新名字/新 key/新 artifact：`observation_read`；不复用旧 `read`/READ_VERSION/read_key/prompt；旧 read 原样 legacy；
- 非权威：Step4 `read_mode=required` 策略可把它当硬依赖；`none` 策略/0-LLM lane 不依赖；失败不缓存、不落 artifact。
"""
from __future__ import annotations

import json
import math
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from src.infrastructure.ai_client import AIResponse, VisualMode, VisualPart
from src.infrastructure.ai_factory import AIFactory
from src.store import keys
from src.utils.path_utils import resolve_project_root

SCHEMA = "observation_read/v1"
ALLOWED_PRESETS = ("structure", "volatility", "levels", "events")
_TOP_KEYS = {"bias", "horizon", "confidence", "scenario", "summary", "timeframe_alignment",
             "key_levels", "risks", "evidence", "caveats"}
_BIAS = ("bullish", "bearish", "neutral")
_HORIZON = ("micro", "macro", "both", "none")
_ALIGN = ("bullish_aligned", "bearish_aligned", "mixed", "conflicting", "unclear")
_ROLES = ("support", "resistance", "trigger_up", "trigger_down", "invalidation", "other")


class ObservationReadError(RuntimeError):
    """LLM 调用/解析/校验最终失败；不缓存、不落 artifact（fail-closed for required strategies）。"""


# ── config / prompt ───────────────────────────────────────────────
def _root() -> Path:
    return Path(resolve_project_root())


def load_read_config() -> dict:
    p = _root() / "config" / "observation_read.yaml"
    cfg = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return validate_read_config(cfg)


def validate_read_config(cfg: Optional[dict]) -> dict:
    if not isinstance(cfg, dict):
        raise ValueError("observation_read config 必须是 mapping")
    if int(cfg.get("schema") or 0) != 1:
        raise ValueError("observation_read.schema 必须为 1")
    prompt_rel = str(cfg.get("prompt") or "")
    if not prompt_rel or not (_root() / prompt_rel).is_file():
        raise ValueError(f"observation_read.prompt 不存在: {prompt_rel!r}")
    t = cfg.get("temperature")
    if not isinstance(t, (int, float)) or not (0 <= float(t) <= 1):
        raise ValueError("observation_read.temperature 应在 0..1")
    mo = cfg.get("max_output_tokens")
    if not isinstance(mo, int) or not (64 <= mo <= 16384):
        raise ValueError("observation_read.max_output_tokens 应在 64..16384")
    r = cfg.get("retries")
    if not isinstance(r, int) or not (0 <= r <= 3):
        raise ValueError("observation_read.retries 应在 0..3")
    if str(cfg.get("response_format") or "") != "json_object":
        raise ValueError("observation_read.response_format 必须为 json_object")
    if str(cfg.get("image_preset") or "") not in ALLOWED_PRESETS:
        raise ValueError(f"observation_read.image_preset 必须是 {ALLOWED_PRESETS}")
    if cfg.get("images") is not True:
        raise ValueError("observation_read v1 要求 images: true（must 带两周期 PNG；非 vision client 直接报错）")
    return cfg


def prompt_text(cfg: dict) -> str:
    return (_root() / cfg["prompt"]).read_text(encoding="utf-8")


def prompt_hash(cfg: dict) -> str:
    return keys.canon_hash(prompt_text(cfg))


def read_config_hash(cfg: dict) -> str:
    return keys.canon_hash(cfg)


def build_read_prompt(observation: dict, read_cfg: dict, *, symbol: str, ts: int,
                      profile: str) -> str:
    tfs = observation.get("timeframes") or {}
    macro_iv = str((tfs.get("macro") or {}).get("interval") or "macro")
    micro_iv = str((tfs.get("micro") or {}).get("interval") or "micro")
    # 去掉构建时间戳等易变元数据：同一 Observation 内容必须得到同一 prompt/read key（缓存可复用）。
    obs_for_prompt = {k: v for k, v in observation.items() if k not in ("created_at",)}
    obs_json = json.dumps(obs_for_prompt, ensure_ascii=False, separators=(",", ":"))
    txt = prompt_text(read_cfg)
    repl = {
        "<<SYMBOL>>": str(symbol), "<<TS_ISO>>": keys.iso_of(int(ts)), "<<PROFILE>>": str(profile),
        "<<MACRO_INTERVAL>>": macro_iv, "<<MICRO_INTERVAL>>": micro_iv,
        "<<OBSERVATION_KEY>>": str(observation.get("key") or ""),
        "<<OBSERVATION_JSON>>": obs_json,
    }
    for k, v in repl.items():
        txt = txt.replace(k, v)
    return txt


# ── strict output validation ─────────────────────────────────────
def _require_str(v, name: str, *, min_len: int = 1, max_len: int = 1200) -> str:
    if not isinstance(v, str):
        raise ValueError(f"{name} 必须是 string")
    s = v.strip()
    if len(s) < min_len or len(s) > max_len:
        raise ValueError(f"{name} 长度应在 {min_len}..{max_len}")
    return s


def _require_str_list(v, name: str, *, max_n: int, min_n: int = 0, max_len: int = 300) -> List[str]:
    if not isinstance(v, list) or not (min_n <= len(v) <= max_n):
        raise ValueError(f"{name} 必须是 list（{min_n}..{max_n} 项）")
    out = []
    for i, x in enumerate(v):
        out.append(_require_str(x, f"{name}[{i}]", max_len=max_len))
    return out


def validate_read_payload(obj: Any) -> dict:
    """严格校验 LLM 输出（额外字段直接拒绝，防 action/order 混入）；返回原对象。"""
    if not isinstance(obj, dict):
        raise ValueError("read 必须是 JSON object")
    extra = set(obj) - _TOP_KEYS
    missing = _TOP_KEYS - set(obj)
    if extra or missing:
        raise ValueError(f"read 字段不符: missing={sorted(missing)} extra={sorted(extra)}")
    _require_str(obj["bias"], "bias", max_len=16)
    if obj["bias"] not in _BIAS:
        raise ValueError(f"bias 非法: {obj['bias']!r}（{_BIAS}）")
    _require_str(obj["horizon"], "horizon", max_len=16)
    if obj["horizon"] not in _HORIZON:
        raise ValueError(f"horizon 非法: {obj['horizon']!r}（{_HORIZON}）")
    c = obj["confidence"]
    if isinstance(c, bool) or not isinstance(c, (int, float)) or not math.isfinite(float(c)) or not (0.0 <= float(c) <= 1.0):
        raise ValueError("confidence 必须是 0..1 的有限数值")
    if float(c) >= 1.0:
        raise ValueError("confidence 不能为 1.0（prompt: never use 1.0）")
    scen = _require_str(obj["scenario"], "scenario", max_len=400)
    if len(scen.split()) > 42:
        raise ValueError("scenario 最多 42 words")
    _require_str(obj["summary"], "summary", max_len=3000)
    _require_str(obj["timeframe_alignment"], "timeframe_alignment", max_len=24)
    if obj["timeframe_alignment"] not in _ALIGN:
        raise ValueError(f"timeframe_alignment 非法: {obj['timeframe_alignment']!r}（{_ALIGN}）")

    kl = obj["key_levels"]
    if not isinstance(kl, list) or len(kl) > 21:
        raise ValueError("key_levels 必须是 list（<=21 项）")
    for i, x in enumerate(kl):
        if not isinstance(x, dict) or set(x) != {"label", "price", "role", "source"}:
            raise ValueError(f"key_levels[{i}] 必须恰有 label/price/role/source")
        _require_str(x["label"], f"key_levels[{i}].label", max_len=120)
        _require_str(x["source"], f"key_levels[{i}].source", max_len=200)
        pr = x["price"]
        if isinstance(pr, bool) or not isinstance(pr, (int, float)) or not math.isfinite(float(pr)) or float(pr) <= 0:
            raise ValueError(f"key_levels[{i}].price 必须是正有限数")
        if x["role"] not in _ROLES:
            raise ValueError(f"key_levels[{i}].role 非法: {x['role']!r}")

    _require_str_list(obj["risks"], "risks", max_n=10, max_len=400)
    _require_str_list(obj["caveats"], "caveats", max_n=10, max_len=400)
    ev = obj["evidence"]
    if not isinstance(ev, list) or not (1 <= len(ev) <= 21):
        raise ValueError("evidence 必须是 1..21 项的 list")
    for i, x in enumerate(ev):
        if not isinstance(x, dict) or set(x) != {"observation_path", "note"}:
            raise ValueError(f"evidence[{i}] 必须恰有 observation_path/note")
        _require_str(x["observation_path"], f"evidence[{i}].observation_path", max_len=200)
        _require_str(x["note"], f"evidence[{i}].note", max_len=400)
    return obj


def parse_read_response(text: str) -> dict:
    """剥离可能的 markdown fence → JSON decode → 严格 schema 校验。"""
    s = (text or "").strip()
    if not s:
        raise ValueError("empty response")
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    try:
        obj = json.loads(s)
    except Exception as exc:  # noqa: BLE001
        i, j = s.find("{"), s.rfind("}")
        if i >= 0 and j > i:
            try:
                obj = json.loads(s[i:j + 1])
            except Exception:
                raise ValueError(f"invalid JSON: {exc}") from exc
        else:
            raise ValueError(f"invalid JSON: {exc}") from exc
    return validate_read_payload(obj)


# ── grounding validation（路径解析 + source/price 匹配；确定性，0 LLM）──
def _resolve_observation_path(obj: Any, path: str) -> Any:
    """解析 Observation 内的 dotted/indexed 路径（a.b[0].c）。

    支持 key 本身含点（如 Fibonacci `retracements["0.618"]`）；按当前 dict 的实际 key 做最长匹配，
    list 用 `[i]`。失败抛 KeyError/IndexError/ValueError。
    """
    if not isinstance(path, str) or not path.strip():
        raise ValueError("empty path")

    def _walk(cur: Any, rest: str) -> Any:
        if rest == "":
            return cur
        if isinstance(cur, list):
            m = re.match(r"^\[(\d+)\](?:\.(.*))?$", rest)
            if not m:
                raise KeyError(f"expected [index] in {rest!r}")
            idx = int(m.group(1))
            if idx >= len(cur):
                raise IndexError(f"missing index {idx}")
            return _walk(cur[idx], m.group(2) or "")
        if isinstance(cur, dict):
            for key in sorted(cur.keys(), key=lambda k: len(str(k)), reverse=True):
                k = str(key)
                if rest == k:
                    return cur[key]
                if rest.startswith(k + "."):
                    return _walk(cur[key], rest[len(k) + 1:])
                if rest.startswith(k + "["):
                    return _walk(cur[key], rest[len(k):])
            raise KeyError(f"missing path at {rest!r}")
        raise KeyError(f"cannot descend into {type(cur).__name__} at {rest!r}")

    return _walk(obj, path)


def _numeric_candidates(v: Any) -> List[float]:
    out: List[float] = []
    if isinstance(v, bool):
        return out
    if isinstance(v, (int, float)):
        if math.isfinite(float(v)):
            out.append(float(v))
    elif isinstance(v, dict):
        for k in ("value", "level", "center", "price"):
            x = v.get(k)
            if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(float(x)):
                out.append(float(x))
    return out


def validate_read_grounding(read: dict, observation: dict) -> dict:
    """Step3 grounding：evidence 路径必须可解析；key_levels.source 必须解析并与 price 匹配。

    对齐 prompt 的确定性校验（0 LLM）：
    - evidence[i].observation_path 必须 resolve；
    - key_levels[i].source 必须 resolve 到标量或 {value|level|center|price}，且与 price 匹配；
      容差 max(1e-6, abs(value)*1e-5)（允许合理四舍五入；挡住错字段/错价位）。
    失败抛 ValueError（调用方→重试反馈/最终 ObservationReadError）。
    """
    errors: List[str] = []
    ev = read.get("evidence") or []
    for i, e in enumerate(ev):
        path = str(e.get("observation_path") or "")
        try:
            _resolve_observation_path(observation, path)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"evidence[{i}].observation_path does not resolve: {path!r} ({exc})")
    kl = read.get("key_levels") or []
    for i, x in enumerate(kl):
        src = str(x.get("source") or "")
        try:
            v = _resolve_observation_path(observation, src)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"key_levels[{i}].source does not resolve: {src!r} ({exc})")
            continue
        cands = _numeric_candidates(v)
        if not cands:
            errors.append(f"key_levels[{i}].source resolves to non-numeric value: {src!r}")
            continue
        price = float(x.get("price"))
        if not any(abs(price - c) <= max(1e-6, abs(c) * 1e-5) for c in cands):
            errors.append(f"key_levels[{i}].price={price} does not match {src!r} value(s)={cands}")
    if errors:
        raise ValueError("grounding failed: " + "; ".join(errors[:6]))
    return {"evidence_ok": len(ev), "key_levels_ok": len(kl)}


# ── LLM call ─────────────────────────────────────────────────────
def _build_client(sys_cfg: dict):
    return AIFactory.create_client(config_dict=sys_cfg)


def _usage_dict(response: Any) -> Optional[dict]:
    if not isinstance(response, AIResponse) or response.usage is None:
        return None
    u = response.usage
    return {"in": getattr(u, "prompt_token_count", None), "out": getattr(u, "candidates_token_count", None),
            "total": getattr(u, "total_token_count", None)}


def read_observation(symbol: str, ts: int, observation: dict, read_cfg: dict, sys_cfg: dict,
                     image_bytes: Dict[str, bytes], *, client: Any = None,
                     profile: str) -> dict:
    """调 LLM 并把 read 解析/校验为严格 payload；失败重试 retries 次后抛 ObservationReadError。

    image_bytes: {"macro": png bytes, "micro": png bytes}。图片不落盘、不进 artifact。
    返回 {read, llm, model, prompt_hash, read_config_hash, visual_hash, read_key, image_preset}。
    """
    read_cfg = validate_read_config(read_cfg or load_read_config())
    model = keys.model_of(sys_cfg)
    prompt = build_read_prompt(observation, read_cfg, symbol=symbol, ts=int(ts), profile=profile)
    ph = keys.canon_hash(prompt)
    ch = read_config_hash(read_cfg)
    vh = keys.visual_hash()
    rkey = keys.observation_read_key(str(observation.get("key") or ""), model, ph, ch,
                                     read_cfg["image_preset"], vh)
    client = client or _build_client(sys_cfg)
    if getattr(client, "visual_mode", None) != VisualMode.IMAGE:
        raise ObservationReadError("当前 model/client 不支持 vision（observation_read v1 必须带两周期 PNG）")
    labels = []
    visual_parts = []
    for tfn in ("macro", "micro"):
        if tfn not in image_bytes or not image_bytes[tfn]:
            raise ObservationReadError(f"缺少 {tfn} PNG 输入")
        tf_blk = (observation.get("timeframes") or {}).get(tfn) or {}
        iv = str(tf_blk.get("interval") or tfn)
        label = f"{tfn} {iv}"
        labels.append(label)
        visual_parts.append(VisualPart(mime_type="image/png", data=image_bytes[tfn], label=label))

    retries = int(read_cfg["retries"])
    t0 = time.monotonic()
    attempts = 0
    last_err: Optional[str] = None
    parsed: Optional[dict] = None
    meta: Dict[str, Any] = {}
    attempt_usages: List[Optional[dict]] = []
    attempt_errors: List[str] = []
    retry_prompt_text: Optional[str] = None
    for attempt in range(retries + 1):
        attempts += 1
        usage = None
        prompt_for_attempt = prompt if attempt == 0 else (
            prompt + "\n\n# RETRY CORRECTION\nPrevious output failed validation: "
            + str(last_err or "invalid output") + "\nReturn the complete corrected JSON object only."
        )
        if attempt > 0:
            retry_prompt_text = prompt_for_attempt
        try:
            client.begin_session(system_instruction=None, visual_parts=visual_parts, model=model)
            try:
                response = client.generate_content(
                    model=model,
                    contents=[{"role": "user", "text": prompt_for_attempt}],
                    temperature=float(read_cfg["temperature"]),
                    response_json=True,
                    max_output_tokens=int(read_cfg["max_output_tokens"]),
                )
            finally:
                try:
                    client.end_session()
                except Exception:  # noqa: BLE001
                    pass
            text = response.text if isinstance(response, AIResponse) else str(response)
            text = (text or "").strip()
            usage = _usage_dict(response)
            meta = {
                "raw_text": text or None,
                "reasoning_content": (response.reasoning_content if isinstance(response, AIResponse) else None),
                "usage": usage,
                "finish_reason": (response.finish_reason if isinstance(response, AIResponse) else None),
                "attempts": attempts,
                "temperature": float(read_cfg["temperature"]),
                "max_output_tokens": int(read_cfg["max_output_tokens"]),
                "response_format": "json_object",
                "images": labels,
                "image_preset": read_cfg["image_preset"],
            }
            if not text:
                raise ValueError("empty response")
            candidate = parse_read_response(text)
            validate_read_grounding(candidate, observation)
            parsed = candidate
            last_err = None
            break
        except Exception as exc:  # noqa: BLE001 - 重试/最终转 ObservationReadError
            last_err = f"{type(exc).__name__}: {exc}"
            attempt_errors.append(f"attempt {attempts}: {last_err}")
            if attempt < retries:
                continue
        finally:
            attempt_usages.append(usage)
    elapsed_ms = int((time.monotonic() - t0) * 1000)
    if parsed is None:
        raise ObservationReadError(f"observation_read failed after {attempts} attempt(s): {last_err}; errors={attempt_errors}")
    # 费用可观测：保留最后一次 usage（旧语义）并额外记录各次/合计（含失败尝试，若有）
    totals = {"in": 0, "out": 0, "total": 0}
    for u in attempt_usages:
        if u:
            for k in totals:
                totals[k] += int(u.get(k) or 0)
    meta["attempts"] = attempts
    meta["usage_attempts"] = attempt_usages
    meta["usage_total"] = totals
    meta["attempt_errors"] = attempt_errors
    meta["prompt_text"] = prompt
    meta["prompt_chars"] = len(prompt)
    meta["retry_prompt_text"] = retry_prompt_text
    meta["retry_prompt_chars"] = len(retry_prompt_text) if retry_prompt_text else None
    meta["elapsed_ms"] = elapsed_ms
    return {"read": parsed, "llm": meta, "model": model, "prompt_hash": ph,
            "read_config_hash": ch, "visual_hash": vh, "read_key": rkey,
            "image_preset": read_cfg["image_preset"], "images": labels,
            "elapsed_ms": elapsed_ms}
