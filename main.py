import asyncio
import base64
import json
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from config import get_settings

ALL_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"]
HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
}


def serialize_headers(raw_headers: list[tuple[bytes, bytes]]) -> list[dict[str, str]]:
    return [
        {"name": name.decode("latin-1"), "value": value.decode("latin-1")}
        for name, value in raw_headers
    ]


def serialize_body(body: bytes) -> dict[str, Any]:
    text: str | None
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        text = None

    return {
        "size_bytes": len(body),
        "text_utf8": text,
        "base64": base64.b64encode(body).decode("ascii"),
    }


def filter_request_headers(raw_headers: list[tuple[bytes, bytes]]) -> list[tuple[str, str]]:
    filtered: list[tuple[str, str]] = []
    for name_raw, value_raw in raw_headers:
        name = name_raw.decode("latin-1")
        if name.lower() in HOP_BY_HOP_HEADERS or name.lower() == "host":
            continue
        filtered.append((name, value_raw.decode("latin-1")))
    return filtered


def filter_response_headers(raw_headers: list[tuple[bytes, bytes]]) -> dict[str, str]:
    filtered: dict[str, str] = {}
    for name_raw, value_raw in raw_headers:
        name = name_raw.decode("latin-1")
        if name.lower() in HOP_BY_HOP_HEADERS:
            continue
        filtered[name] = value_raw.decode("latin-1")
    return filtered


def build_upstream_url(target_domain: str, raw_path: bytes, query_string: bytes) -> str:
    path = raw_path.decode("latin-1") if raw_path else "/"
    if not path.startswith("/"):
        path = f"/{path}"

    upstream = f"{target_domain}{path}"
    if query_string:
        upstream = f"{upstream}?{query_string.decode('latin-1')}"
    return upstream


class TrafficLogger:
    def __init__(self, start_time: str) -> None:
        self.start_time = start_time
        self.path = Path("logs") / f"{start_time}.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()
        self._records: list[dict[str, Any]] = []

    async def write(self, record: dict[str, Any]) -> None:
        async with self._lock:
            self._records.append(record)
            payload = {"start_time": self.start_time, "records": self._records}
            self.path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
            )


@asynccontextmanager
async def lifespan(app: FastAPI):
    start_time = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    settings = get_settings()
    app.state.client = httpx.AsyncClient(
        follow_redirects=False,
        timeout=httpx.Timeout(settings.timeout),
    )
    app.state.traffic_logger = TrafficLogger(start_time=start_time) if settings.log_traffic else None
    try:
        yield
    finally:
        await app.state.client.aclose()


app = FastAPI(
    title="Configurable Proxy",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifespan,
)


@app.api_route("/", methods=ALL_METHODS)
@app.api_route("/{full_path:path}", methods=ALL_METHODS)
async def proxy(request: Request, full_path: str = "") -> Response:
    del full_path
    client: httpx.AsyncClient = request.app.state.client
    traffic_logger: TrafficLogger = request.app.state.traffic_logger
    settings = get_settings()

    request_body = await request.body()
    raw_path: bytes = request.scope.get("raw_path", b"/")
    query_string: bytes = request.scope.get("query_string", b"")
    upstream_url = build_upstream_url(settings.target_domain, raw_path, query_string)
    outgoing_headers = filter_request_headers(request.headers.raw)

    started_at = time.perf_counter()
    request_time = datetime.now(timezone.utc).isoformat()

    base_record: dict[str, Any] = {
        "timestamp_utc": request_time,
        "client": {
            "host": request.client.host if request.client else None,
            "port": request.client.port if request.client else None,
        },
        "request": {
            "method": request.method,
            "scheme": request.scope.get("scheme"),
            "http_version": request.scope.get("http_version"),
            "path": request.url.path,
            "query": request.url.query,
            "upstream_url": upstream_url,
            "headers": serialize_headers(request.headers.raw),
            "body": serialize_body(request_body),
        },
    }

    try:
        upstream_response = await client.request(
            method=request.method,
            url=upstream_url,
            headers=outgoing_headers,
            content=request_body,
        )
        duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
        response_body = upstream_response.content
        response_headers = filter_response_headers(upstream_response.headers.raw)

        record = {
            **base_record,
            "duration_ms": duration_ms,
            "response": {
                "status_code": upstream_response.status_code,
                "reason_phrase": upstream_response.reason_phrase,
                "headers": serialize_headers(upstream_response.headers.raw),
                "body": serialize_body(response_body),
            },
        }
        if traffic_logger:
            await traffic_logger.write(record)

        return Response(
            content=response_body,
            status_code=upstream_response.status_code,
            headers=response_headers,
        )
    except Exception as exc:
        duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
        record = {
            **base_record,
            "duration_ms": duration_ms,
            "error": {"type": type(exc).__name__, "message": str(exc)},
        }
        if traffic_logger:
            await traffic_logger.write(record)
        return JSONResponse(
            status_code=502,
            content={"detail": "Bad Gateway", "error": str(exc)},
        )
