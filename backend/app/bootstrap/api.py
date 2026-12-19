from time import perf_counter

from fastapi import FastAPI, Request
from opentelemetry.trace import Status, StatusCode

from app.api.v1.router import router as v1_router
from app.api.v1.routes.system import read_bronze_freshness, read_bronze_state
from app.core.telemetry import (
    configure_telemetry,
    get_tracer,
    register_bronze_freshness_reader,
    record_http_request,
    register_bronze_state_reader,
)

configure_telemetry("nexus2-api")
register_bronze_freshness_reader(read_bronze_freshness)
register_bronze_state_reader(read_bronze_state)
app = FastAPI(
    title="Nexus2 Local Data Workbench",
    version="0.1.0",
    description="Extração controlada e descoberta de dados do Nexus 2.0.",
)
app.include_router(v1_router)


@app.middleware("http")
async def trace_http_requests(request: Request, call_next):
    with get_tracer(__name__).start_as_current_span(
        "nexus2.http.request"
    ) as span:
        span.set_attribute("http.request.method", request.method)
        started_at = perf_counter()
        try:
            response = await call_next(request)
        except Exception as error:
            route = request.scope.get("route")
            route_path = getattr(route, "path", "unmatched")
            span.set_attribute("http.route", route_path)
            span.set_attribute("error.type", type(error).__name__)
            span.set_status(Status(StatusCode.ERROR))
            record_http_request(
                request.method,
                route_path,
                500,
                perf_counter() - started_at,
            )
            raise
        route = request.scope.get("route")
        route_path = getattr(route, "path", "unmatched")
        span.set_attribute("http.route", route_path)
        span.set_attribute("http.response.status_code", response.status_code)
        if response.status_code >= 500:
            span.set_status(Status(StatusCode.ERROR))
        record_http_request(
            request.method,
            route_path,
            response.status_code,
            perf_counter() - started_at,
        )
        span.set_attribute(
            "http.server.duration_seconds",
            perf_counter() - started_at,
        )
        return response
