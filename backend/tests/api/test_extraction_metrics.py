import asyncio

import httpx
import pytest
from fastapi import HTTPException

from app.api.v1.routes import system
from app.core.settings import settings


def test_extraction_metrics_reads_gobi_and_bronze_vectors(monkeypatch):
    queries = []

    def handle(request):
        query = request.url.params["query"]
        queries.append(query)
        if "nexus2_gobi_requests_total" in query:
            result = [
                {
                    "metric": {
                        "report_id": "150",
                        "outcome": "success",
                        "http_status_code": "200",
                    },
                    "value": [1797444000, "4"],
                }
            ]
        else:
            result = [
                {
                    "metric": {"report_id": "150"},
                    "value": [1797444000, "12.5"],
                }
            ]
        return httpx.Response(
            200,
            json={
                "status": "success",
                "data": {"resultType": "vector", "result": result},
            },
            request=request,
        )

    original_client = httpx.AsyncClient
    transport = httpx.MockTransport(handle)
    monkeypatch.setattr(
        system.httpx,
        "AsyncClient",
        lambda **kwargs: original_client(transport=transport, **kwargs),
    )
    monkeypatch.setattr(settings, "prometheus_url", "http://prometheus:9090")

    response = asyncio.run(system.get_extraction_metrics())

    assert response.window_seconds == 300
    assert response.expected_refresh_seconds == 30
    assert response.gobi_requests[0].report_id == 150
    assert response.gobi_requests[0].outcome == "success"
    assert response.gobi_requests[0].http_status_code == "200"
    assert response.gobi_requests[0].requests == 4
    assert response.bronze_rows_per_second[0].rows_per_second == 12.5
    assert len(queries) == 2
    assert all("[5m]" in query for query in queries)


def test_extraction_metrics_surfaces_prometheus_unavailability(monkeypatch):
    def handle(request):
        return httpx.Response(503, request=request)

    original_client = httpx.AsyncClient
    transport = httpx.MockTransport(handle)
    monkeypatch.setattr(
        system.httpx,
        "AsyncClient",
        lambda **kwargs: original_client(transport=transport, **kwargs),
    )
    monkeypatch.setattr(settings, "prometheus_url", "http://prometheus:9090")

    with pytest.raises(HTTPException) as error:
        asyncio.run(system.get_extraction_metrics())

    assert error.value.status_code == 503
    assert "Prometheus indisponível" in error.value.detail
