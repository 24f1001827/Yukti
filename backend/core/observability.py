from collections import defaultdict, deque
from contextvars import ContextVar
from datetime import datetime, timezone
import math
import re
from threading import Lock
import time
from typing import Any
import uuid

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

from core.config import (
    LANGCHAIN_API_KEY,
    LANGCHAIN_PROJECT,
    LANGCHAIN_TRACING_V2,
    LOG_FORMAT,
    METRICS_TOKEN,
    MLFLOW_TRACKING_URI,
    SENTRY_DSN,
    SENTRY_TRACES_SAMPLE_RATE,
)

request_id_ctx: ContextVar[str] = ContextVar("yukti_request_id", default="-")
_SAFE_REQ_ID_RE = re.compile(r"^[A-Za-z0-9._-]{4,64}$")


def get_request_id() -> str:
    return request_id_ctx.get()


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(sorted_vals[int(k)], 2)
    d0 = sorted_vals[f] * (c - k)
    d1 = sorted_vals[c] * (k - f)
    return round(d0 + d1, 2)


class TelemetryStore:
    """Thread-safe in-memory APM, route latency, error ring-buffer, and AI Advisor telemetry."""

    def __init__(self) -> None:
        self._lock = Lock()
        self.started_at = datetime.now(timezone.utc)
        self.started_mono = time.monotonic()
        self.in_flight = 0
        self.total_requests = 0
        self.status_classes: dict[str, int] = defaultdict(int)
        self.latencies_ms: deque[float] = deque(maxlen=2000)
        self.route_stats: dict[str, dict[str, Any]] = {}
        self.prometheus_counters: dict[tuple[str, str, str], int] = defaultdict(int)
        self.recent_errors: deque[dict[str, Any]] = deque(maxlen=50)

        # AI Advisor counters
        self.ai_queries_llm = 0
        self.ai_queries_fallback = 0
        self.ai_tool_calls = 0
        self.ai_proposals_created = 0
        self.ai_proposals_confirmed = 0
        self.ai_errors = 0
        self.ai_latencies_ms: deque[float] = deque(maxlen=500)

        self.sentry_active = False

    def record_http(
        self,
        *,
        request_id: str,
        method: str,
        route: str,
        raw_path: str,
        status_code: int,
        duration_ms: float,
    ) -> None:
        status_class = f"{status_code // 100}xx"
        key = f"{method} {route}"
        now_iso = datetime.now(timezone.utc).isoformat()

        with self._lock:
            self.total_requests += 1
            self.status_classes[status_class] += 1
            self.latencies_ms.append(duration_ms)
            self.prometheus_counters[(method, route, status_class)] += 1

            entry = self.route_stats.get(key)
            if entry is None:
                entry = {
                    "method": method,
                    "route": route,
                    "calls": 0,
                    "errors_4xx": 0,
                    "errors_5xx": 0,
                    "total_ms": 0.0,
                    "max_ms": 0.0,
                }
                self.route_stats[key] = entry

            entry["calls"] += 1
            entry["total_ms"] += duration_ms
            if duration_ms > entry["max_ms"]:
                entry["max_ms"] = round(duration_ms, 2)
            if 400 <= status_code < 500:
                entry["errors_4xx"] += 1
            elif status_code >= 500:
                entry["errors_5xx"] += 1

            # Skip routine unauthenticated session checks (401 on /auth/me) from error feed noise
            is_routine_probe = status_code == 401 and raw_path == "/auth/me"
            if status_code >= 400 and not is_routine_probe:
                self.recent_errors.appendleft(
                    {
                        "timestamp": now_iso,
                        "request_id": request_id,
                        "method": method,
                        "path": raw_path,
                        "status_code": status_code,
                        "duration_ms": round(duration_ms, 2),
                    }
                )

    def record_ai_chat(
        self,
        *,
        used_llm: bool,
        duration_ms: float,
        tool_calls: int = 0,
        proposals: int = 0,
        errored: bool = False,
    ) -> None:
        with self._lock:
            if used_llm:
                self.ai_queries_llm += 1
            else:
                self.ai_queries_fallback += 1
            self.ai_tool_calls += int(tool_calls)
            self.ai_proposals_created += int(proposals)
            if errored:
                self.ai_errors += 1
            self.ai_latencies_ms.append(duration_ms)

    def record_ai_proposal_confirmed(self) -> None:
        with self._lock:
            self.ai_proposals_confirmed += 1

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            uptime_sec = round(time.monotonic() - self.started_mono, 1)
            sorted_lat = sorted(self.latencies_ms)
            avg_ms = round(sum(sorted_lat) / len(sorted_lat), 2) if sorted_lat else 0.0

            sorted_ai_lat = sorted(self.ai_latencies_ms)
            ai_avg_ms = round(sum(sorted_ai_lat) / len(sorted_ai_lat), 2) if sorted_ai_lat else 0.0

            routes_out = []
            for r in self.route_stats.values():
                calls = r["calls"] or 1
                routes_out.append(
                    {
                        "method": r["method"],
                        "route": r["route"],
                        "calls": r["calls"],
                        "avg_ms": round(r["total_ms"] / calls, 2),
                        "max_ms": round(r["max_ms"], 2),
                        "errors_4xx": r["errors_4xx"],
                        "errors_5xx": r["errors_5xx"],
                    }
                )
            routes_out.sort(key=lambda x: (x["errors_5xx"], x["calls"], x["avg_ms"]), reverse=True)

            c2 = self.status_classes.get("2xx", 0)
            c4 = self.status_classes.get("4xx", 0)
            c5 = self.status_classes.get("5xx", 0)
            err_rate = round((c5 / self.total_requests) * 100.0, 2) if self.total_requests else 0.0

            return {
                "started_at": self.started_at.isoformat(),
                "uptime_seconds": uptime_sec,
                "http": {
                    "total_requests": self.total_requests,
                    "in_flight": self.in_flight,
                    "status_2xx": c2,
                    "status_4xx": c4,
                    "status_5xx": c5,
                    "error_5xx_rate_pct": err_rate,
                    "avg_ms": avg_ms,
                    "p50_ms": _percentile(sorted_lat, 50),
                    "p95_ms": _percentile(sorted_lat, 95),
                    "p99_ms": _percentile(sorted_lat, 99),
                },
                "ai_advisor": {
                    "total_queries": self.ai_queries_llm + self.ai_queries_fallback,
                    "llm_queries": self.ai_queries_llm,
                    "fallback_queries": self.ai_queries_fallback,
                    "tool_calls": self.ai_tool_calls,
                    "proposals_created": self.ai_proposals_created,
                    "proposals_confirmed": self.ai_proposals_confirmed,
                    "errors": self.ai_errors,
                    "avg_ms": ai_avg_ms,
                    "p95_ms": _percentile(sorted_ai_lat, 95),
                },
                "integrations": {
                    "log_format": LOG_FORMAT if LOG_FORMAT in ("text", "json") else "text",
                    "sentry_configured": bool(SENTRY_DSN),
                    "sentry_active": self.sentry_active,
                    "langsmith_enabled": bool(LANGCHAIN_TRACING_V2 and LANGCHAIN_API_KEY),
                    "langsmith_project": LANGCHAIN_PROJECT if (LANGCHAIN_TRACING_V2 and LANGCHAIN_API_KEY) else None,
                    "mlflow_configured": bool(MLFLOW_TRACKING_URI),
                    "prometheus_token_configured": bool(METRICS_TOKEN),
                },
                "top_routes": routes_out[:20],
                "recent_errors": list(self.recent_errors)[:25],
            }

    def render_prometheus(self) -> str:
        snap = self.snapshot()
        h = snap["http"]
        ai = snap["ai_advisor"]
        lines = [
            "# HELP yukti_uptime_seconds Seconds since FastAPI process startup.",
            "# TYPE yukti_uptime_seconds gauge",
            f"yukti_uptime_seconds {snap['uptime_seconds']}",
            "# HELP yukti_http_in_flight_requests Currently executing HTTP requests.",
            "# TYPE yukti_http_in_flight_requests gauge",
            f"yukti_http_in_flight_requests {h['in_flight']}",
            "# HELP yukti_http_request_duration_ms Rolling HTTP latency percentiles in milliseconds.",
            "# TYPE yukti_http_request_duration_ms gauge",
            f'yukti_http_request_duration_ms{{quantile="0.5"}} {h["p50_ms"]}',
            f'yukti_http_request_duration_ms{{quantile="0.95"}} {h["p95_ms"]}',
            f'yukti_http_request_duration_ms{{quantile="0.99"}} {h["p99_ms"]}',
            "# HELP yukti_http_requests_total Total HTTP requests by method, route, and status class.",
            "# TYPE yukti_http_requests_total counter",
        ]
        with self._lock:
            for (method, route, sc), count in sorted(self.prometheus_counters.items()):
                safe_route = route.replace("\\", "\\\\").replace('"', '\\"')
                lines.append(
                    f'yukti_http_requests_total{{method="{method}",route="{safe_route}",status="{sc}"}} {count}'
                )

        lines.extend(
            [
                "# HELP yukti_ai_chat_queries_total Total Yukti AI Advisor queries.",
                "# TYPE yukti_ai_chat_queries_total counter",
                f'yukti_ai_chat_queries_total{{mode="llm"}} {ai["llm_queries"]}',
                f'yukti_ai_chat_queries_total{{mode="fallback"}} {ai["fallback_queries"]}',
                "# HELP yukti_ai_tool_calls_total Total tool calls executed by Yukti AI Advisor.",
                "# TYPE yukti_ai_tool_calls_total counter",
                f"yukti_ai_tool_calls_total {ai['tool_calls']}",
                "# HELP yukti_ai_proposals_total Total action proposals generated and confirmed.",
                "# TYPE yukti_ai_proposals_total counter",
                f'yukti_ai_proposals_total{{stage="created"}} {ai["proposals_created"]}',
                f'yukti_ai_proposals_total{{stage="confirmed"}} {ai["proposals_confirmed"]}',
                "",
            ]
        )
        return "\n".join(lines)


telemetry = TelemetryStore()


def init_sentry() -> bool:
    """Initialize Sentry error & performance monitoring when SENTRY_DSN is configured."""
    if not SENTRY_DSN:
        return False
    try:
        import sentry_sdk  # type: ignore

        sentry_sdk.init(
            dsn=SENTRY_DSN,
            traces_sample_rate=SENTRY_TRACES_SAMPLE_RATE,
            send_default_pii=False,
        )
        telemetry.sentry_active = True
        return True
    except ImportError:
        from core.logger import get_logger

        get_logger(__name__).warning("SENTRY_DSN is set, but 'sentry-sdk' is not installed.")
        return False
    except Exception as exc:
        from core.logger import get_logger

        get_logger(__name__).warning("Failed to initialize Sentry: %s", exc)
        return False


class ObservabilityMiddleware(BaseHTTPMiddleware):
    """Assigns X-Request-ID, measures latency, and records rolling APM telemetry."""

    async def dispatch(self, request: Request, call_next):
        incoming_id = (request.headers.get("X-Request-ID") or "").strip()
        req_id = incoming_id if _SAFE_REQ_ID_RE.match(incoming_id) else uuid.uuid4().hex[:12]
        token = request_id_ctx.set(req_id)

        start = time.perf_counter()
        with telemetry._lock:
            telemetry.in_flight += 1

        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            duration_ms = (time.perf_counter() - start) * 1000.0
            response.headers["X-Request-ID"] = req_id
            response.headers["X-Response-Time-Ms"] = f"{duration_ms:.2f}"
            return response
        finally:
            duration_ms = (time.perf_counter() - start) * 1000.0
            with telemetry._lock:
                telemetry.in_flight = max(0, telemetry.in_flight - 1)

            matched_route = request.scope.get("route")
            route_path = getattr(matched_route, "path", None) or request.url.path
            # Skip recording /metrics and /ping keep-alive calls from polluting business API percentiles
            if route_path not in ("/metrics", "/ping"):
                telemetry.record_http(
                    request_id=req_id,
                    method=request.method,
                    route=route_path,
                    raw_path=request.url.path,
                    status_code=status_code,
                    duration_ms=duration_ms,
                )
            request_id_ctx.reset(token)
