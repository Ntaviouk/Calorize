"""Content-Security-Policy violation reports (browsers POST them here; no auth, no DB, one log line per report)."""
import json
import logging
import time
from collections import deque

from fastapi import APIRouter, Request, Response

router = APIRouter(prefix="/api")
log = logging.getLogger("calorize.csp")

MAX_BODY = 16 * 1024
MAX_PER_MINUTE = 60  # a broken page can fire thousands of reports; excess ones are dropped silently
_recent: deque[float] = deque()


def _allowed() -> bool:
    now = time.monotonic()
    while _recent and now - _recent[0] > 60:
        _recent.popleft()
    if len(_recent) >= MAX_PER_MINUTE:
        return False
    _recent.append(now)
    return True


def _clip(value: object, limit: int = 200) -> str:
    return str(value).replace("\n", " ").replace("\r", " ")[:limit]


def _entries(payload: object) -> list[dict]:
    """Both formats: `{"csp-report": {...}}` (report-uri) and `[{"type": "csp-violation", "body": {...}}]` (Reporting API)."""
    if isinstance(payload, dict):
        body = payload.get("csp-report")
        return [body] if isinstance(body, dict) else []
    if isinstance(payload, list):
        return [r["body"] for r in payload if isinstance(r, dict) and isinstance(r.get("body"), dict)]
    return []


@router.post("/csp-report", status_code=204, include_in_schema=False)
async def csp_report(request: Request) -> Response:
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > MAX_BODY:
        return Response(status_code=413)
    raw = b""
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > MAX_BODY:
            return Response(status_code=413)
    try:
        entries = _entries(json.loads(raw))
    except ValueError:
        return Response(status_code=400)
    if _allowed():
        for e in entries[:5]:
            # only the directive and URLs are logged; the page URL's query string is dropped
            directive = e.get("effective-directive") or e.get("effectiveDirective") or e.get("violated-directive")
            blocked = e.get("blocked-uri") or e.get("blockedURL") or e.get("blockedUri")
            document = e.get("document-uri") or e.get("documentURL") or e.get("documentUri")
            log.warning(
                "csp violation directive=%s blocked=%s document=%s",
                _clip(directive), _clip(blocked), _clip(str(document).split("?")[0]),
            )
    return Response(status_code=204)
