import atexit
import os
import threading
from time import monotonic, perf_counter

from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.metrics import Observation
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

_configured = False
_tracer_provider: TracerProvider | None = None
_meter_provider: MeterProvider | None = None
_run_counter = None
_run_duration = None
_partition_counter = None
_partition_duration = None
_row_counter = None
_source_bytes_counter = None
_artifact_bytes_counter = None
_gobi_request_counter = None
_gobi_request_duration = None
_http_request_counter = None
_http_request_duration = None
_state_reader = None
_freshness_reader = None
_state_cache: dict[str, int | float] = {}
_state_cache_time = 0.0
_state_cache_lock = threading.Lock()
_state_gauges_registered = False
_freshness_gauge_registered = False


def configure_telemetry(service_name: str) -> bool:
    global _configured
    global _tracer_provider
    global _meter_provider
    global _run_counter
    global _run_duration
    global _partition_counter
    global _partition_duration
    global _row_counter
    global _source_bytes_counter
    global _artifact_bytes_counter
    global _gobi_request_counter
    global _gobi_request_duration
    global _http_request_counter
    global _http_request_duration

    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "").rstrip("/")
    if not endpoint:
        return False
    if _configured:
        return True

    resource = Resource.create(
        {
            "service.name": os.getenv("OTEL_SERVICE_NAME", service_name),
            "service.namespace": "nexus2",
        }
    )
    trace_endpoint = os.getenv(
        "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT",
        f"{endpoint}/v1/traces",
    )
    metrics_endpoint = os.getenv(
        "OTEL_EXPORTER_OTLP_METRICS_ENDPOINT",
        f"{endpoint}/v1/metrics",
    )
    _tracer_provider = TracerProvider(resource=resource)
    _tracer_provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=trace_endpoint, timeout=5))
    )
    trace.set_tracer_provider(_tracer_provider)

    metric_reader = PeriodicExportingMetricReader(
        OTLPMetricExporter(endpoint=metrics_endpoint, timeout=5),
        export_interval_millis=30_000,
    )
    _meter_provider = MeterProvider(
        resource=resource,
        metric_readers=[metric_reader],
    )
    metrics.set_meter_provider(_meter_provider)

    meter = metrics.get_meter("nexus2.bronze", "1.0.0")
    _run_counter = meter.create_counter(
        "nexus2_bronze_runs",
        unit="{run}",
        description="Completed or failed Bronze extraction runs.",
    )
    _run_duration = meter.create_histogram(
        "nexus2_bronze_run_duration",
        unit="s",
        description="Duration of Bronze extraction runs.",
    )
    _partition_counter = meter.create_counter(
        "nexus2_bronze_partitions",
        unit="{partition}",
        description="Completed or failed Bronze partitions.",
    )
    _partition_duration = meter.create_histogram(
        "nexus2_bronze_partition_duration",
        unit="s",
        description="Duration of Bronze partition extraction.",
    )
    _row_counter = meter.create_counter(
        "nexus2_bronze_rows",
        unit="{row}",
        description="Rows published to Bronze.",
    )
    _source_bytes_counter = meter.create_counter(
        "nexus2_bronze_source_bytes",
        unit="By",
        description="UTF-8 JSON row bytes processed before gzip compression.",
    )
    _artifact_bytes_counter = meter.create_counter(
        "nexus2_bronze_artifact_bytes_written",
        unit="By",
        description="Compressed Bronze artifact bytes published.",
    )
    _gobi_request_counter = meter.create_counter(
        "nexus2_gobi_requests",
        unit="{request}",
        description="GOBI report requests by report and outcome.",
    )
    _gobi_request_duration = meter.create_histogram(
        "nexus2_gobi_request_duration",
        unit="s",
        description="Duration of GOBI report requests.",
    )
    _http_request_counter = meter.create_counter(
        "nexus2_http_requests",
        unit="{request}",
        description="Nexus2 API requests by route and status code.",
    )
    _http_request_duration = meter.create_histogram(
        "nexus2_http_request_duration",
        unit="s",
        description="Duration of Nexus2 API requests.",
    )
    _configured = True
    atexit.register(_meter_provider.shutdown)
    atexit.register(_tracer_provider.shutdown)
    return True


def record_run_duration(
    report_id: int,
    status: str,
    duration_seconds: float,
) -> None:
    if _run_counter is None or _run_duration is None:
        return
    attributes = {"report_id": report_id, "status": status}
    _run_counter.add(1, attributes)
    _run_duration.record(max(0.0, duration_seconds), attributes)


def record_partition(
    report_id: int,
    status: str,
    started_at: float,
    row_count: int = 0,
    source_bytes: int = 0,
    artifact_bytes: int = 0,
) -> None:
    if _partition_counter is None or _partition_duration is None:
        return
    attributes = {"report_id": report_id, "status": status}
    _partition_counter.add(1, attributes)
    _partition_duration.record(perf_counter() - started_at, attributes)
    if status != "completed":
        return
    data_attributes = {"report_id": report_id}
    _row_counter.add(row_count, data_attributes)
    _source_bytes_counter.add(source_bytes, data_attributes)
    _artifact_bytes_counter.add(artifact_bytes, data_attributes)


def get_tracer(name: str):
    return trace.get_tracer(name)


def record_gobi_attempt(
    report_id: int,
    outcome: str,
    started_at: float,
    status_code: int | None = None,
) -> None:
    if _gobi_request_counter is None or _gobi_request_duration is None:
        return
    attributes = {
        "report_id": report_id,
        "outcome": outcome,
        "http_status_code": str(status_code) if status_code is not None else "none",
    }
    _gobi_request_counter.add(1, attributes)
    _gobi_request_duration.record(perf_counter() - started_at, attributes)


def record_http_request(
    method: str,
    route: str,
    status_code: int,
    duration_seconds: float,
) -> None:
    if _http_request_counter is None or _http_request_duration is None:
        return
    attributes = {
        "http.request.method": method,
        "http.route": route,
        "http.response.status_code": status_code,
    }
    _http_request_counter.add(1, attributes)
    _http_request_duration.record(duration_seconds, attributes)


def register_bronze_state_reader(reader) -> None:
    global _state_reader
    global _state_gauges_registered
    if _meter_provider is None or _state_gauges_registered:
        return
    _state_reader = reader
    meter = metrics.get_meter("nexus2.bronze", "1.0.0")
    for metric_name, unit, field_name in (
        ("nexus2_bronze_database_bytes", "By", "database_bytes"),
        ("nexus2_bronze_artifact_bytes", "By", "artifact_bytes"),
        ("nexus2_bronze_disk_free_bytes", "By", "disk_free_bytes"),
        ("nexus2_bronze_active_runs", "{run}", "active_runs"),
        ("nexus2_bronze_queued_runs", "{run}", "queued_runs"),
        ("nexus2_bronze_running_runs", "{run}", "running_runs"),
        ("nexus2_bronze_configured_workers", "{worker}", "configured_workers"),
        (
            "nexus2_bronze_pipeline_refresh_seconds",
            "s",
            "pipeline_refresh_seconds",
        ),
        (
            "nexus2_bronze_oldest_queued_age_seconds",
            "s",
            "oldest_queued_age_seconds",
        ),
        ("nexus2_bronze_stored_rows", "{row}", "stored_rows"),
    ):
        meter.create_observable_gauge(
            metric_name,
            callbacks=[lambda options, field=field_name: _observe_state(field)],
            unit=unit,
            description=f"Current Bronze state: {field_name}.",
        )
    _state_gauges_registered = True


def register_bronze_freshness_reader(reader) -> None:
    global _freshness_reader
    global _freshness_gauge_registered
    if _meter_provider is None or _freshness_gauge_registered:
        return
    _freshness_reader = reader
    metrics.get_meter("nexus2.bronze", "1.0.0").create_observable_gauge(
        "nexus2_bronze_last_success_timestamp_seconds",
        callbacks=[_observe_freshness],
        unit="s",
        description="Unix timestamp of the latest successful run by report.",
    )
    _freshness_gauge_registered = True


def _observe_freshness(options):
    if _freshness_reader is None:
        return []
    return [
        Observation(timestamp, {"report_id": report_id})
        for report_id, timestamp in _freshness_reader().items()
    ]


def _observe_state(field_name: str):
    global _state_cache
    global _state_cache_time
    if _state_reader is None:
        return []
    with _state_cache_lock:
        now = monotonic()
        if now - _state_cache_time >= 10:
            _state_cache = _state_reader()
            _state_cache_time = now
        value = _state_cache.get(field_name)
    if value is None:
        return []
    return [Observation(value)]
