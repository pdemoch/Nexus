import asyncio
import gzip
import json
from datetime import date

from aiohttp import web

from app.core.settings import settings
from app.modules.bronze.infrastructure.gobi.extractor import GobiExtractor


def test_report_150_streams_one_daily_response_without_pagination(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "gobi_token", "test-token")

    async def scenario():
        rows = [
            {"id": index, "amount": index * 2, "dtapedido": "20210101"}
            for index in range(1068)
        ]
        requests = []

        async def handler(request):
            requests.append(dict(request.query))
            return web.json_response(rows)

        application = web.Application()
        application.router.add_get("/v1/reports/150/data", handler)
        runner = web.AppRunner(application)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        monkeypatch.setattr(
            settings,
            "gobi_base_url",
            f"http://127.0.0.1:{port}",
        )

        try:
            result = await GobiExtractor().extract_partition(
                report_id=150,
                run_id="run-test",
                lease_id="attempt-test",
                partition_key="2021-01-01",
                extraction_date=date(2021, 1, 1),
                heartbeat_callback=lambda: None,
            )
        finally:
            await runner.cleanup()

        artifact = tmp_path / result["artifact_path"]
        with gzip.open(artifact, "rt", encoding="utf-8") as stream:
            extracted = [json.loads(line) for line in stream]

        assert result["row_count"] == 1068
        assert result["schema"] == {
            "amount": ["integer"],
            "dtapedido": ["string"],
            "id": ["integer"],
        }
        assert [row["id"] for row in extracted] == list(range(1068))
        assert requests == [
            {
                "streaming": "true",
                "format": "json",
                "start_date": "2021-01-01",
                "end_date": "2021-01-01",
            }
        ]
        assert "limit" not in requests[0]
        assert "offset" not in requests[0]
        assert result["partition_key"] == "2021-01-01"

    asyncio.run(scenario())


def test_empty_snapshot_does_not_replace_current_artifact(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "gobi_token", "test-token")

    async def scenario():
        current = tmp_path / "report=152" / "current.jsonl.gz"
        current.parent.mkdir(parents=True)
        with gzip.open(current, "wt", encoding="utf-8") as stream:
            stream.write('{"sku":"existing"}\n')

        async def handler(_request):
            return web.json_response([])

        application = web.Application()
        application.router.add_get("/v1/reports/152/data", handler)
        runner = web.AppRunner(application)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        monkeypatch.setattr(
            settings,
            "gobi_base_url",
            f"http://127.0.0.1:{port}",
        )

        try:
            try:
                await GobiExtractor().extract_partition(
                    report_id=152,
                    run_id="empty-test",
                    lease_id="attempt-empty",
                    partition_key="current",
                    extraction_date=None,
                    heartbeat_callback=lambda: None,
                )
            except RuntimeError as error:
                assert "veio vazio" in str(error)
            else:
                raise AssertionError("Snapshot vazio deveria falhar.")
        finally:
            await runner.cleanup()

        with gzip.open(current, "rt", encoding="utf-8") as stream:
            assert json.loads(stream.readline()) == {"sku": "existing"}
        assert not list(current.parent.glob(".staging-*"))

    asyncio.run(scenario())


def test_gobi_retries_server_error_before_streaming(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "gobi_token", "test-token")
    attempts_recorded = []
    monkeypatch.setattr(
        "app.modules.bronze.infrastructure.gobi.report_client.record_gobi_attempt",
        lambda report_id, outcome, _started_at, status_code=None: attempts_recorded.append(
            (report_id, outcome, status_code)
        ),
    )

    async def scenario():
        attempts = 0

        async def handler(_request):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                return web.Response(status=503, headers={"Retry-After": "0"})
            return web.json_response([{"id": 7}])

        application = web.Application()
        application.router.add_get("/v1/reports/150/data", handler)
        runner = web.AppRunner(application)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        monkeypatch.setattr(
            settings,
            "gobi_base_url",
            f"http://127.0.0.1:{port}",
        )

        try:
            result = await GobiExtractor().extract_partition(
                report_id=150,
                run_id="retry-test",
                lease_id="attempt-retry",
                partition_key="2021-01-01",
                extraction_date=date(2021, 1, 1),
                heartbeat_callback=lambda: None,
            )
        finally:
            await runner.cleanup()

        assert attempts == 2
        assert result["row_count"] == 1
        assert attempts_recorded == [
            (150, "retry", 503),
            (150, "success", 200),
        ]

    asyncio.run(scenario())


def test_partial_gobi_response_is_not_retried_or_published(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "gobi_token", "test-token")

    async def scenario():
        requests = 0

        async def handler(_request):
            nonlocal requests
            requests += 1
            return web.Response(
                body=b'[{"id":1},',
                content_type="application/json",
            )

        application = web.Application()
        application.router.add_get("/v1/reports/150/data", handler)
        runner = web.AppRunner(application)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        monkeypatch.setattr(
            settings,
            "gobi_base_url",
            f"http://127.0.0.1:{port}",
        )

        try:
            try:
                await GobiExtractor().extract_partition(
                    report_id=150,
                    run_id="partial-test",
                    lease_id="attempt-partial",
                    partition_key="2021-01-01",
                    extraction_date=date(2021, 1, 1),
                    heartbeat_callback=lambda: None,
                )
            except RuntimeError as error:
                assert "Resposta parcial" in str(error)
            else:
                raise AssertionError("A resposta parcial deveria falhar.")
        finally:
            await runner.cleanup()

        report_dir = tmp_path / "report=150"
        assert requests == 1
        assert not list(report_dir.glob("date=*.jsonl.gz"))
        assert not list(report_dir.glob(".staging-*"))

    asyncio.run(scenario())
