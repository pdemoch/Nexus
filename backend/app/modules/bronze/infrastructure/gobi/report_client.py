import asyncio
from contextlib import asynccontextmanager
from datetime import date
from time import perf_counter
from typing import Any, AsyncIterator

import aiohttp
import ijson
from opentelemetry.trace import Status, StatusCode

from app.modules.bronze.application.extraction import ReportReader, ReportSource
from app.core.telemetry import get_tracer, record_gobi_attempt


class GobiReportReader:
    def __init__(
        self,
        session: aiohttp.ClientSession,
        base_url: str,
        token: str,
        timeout_seconds: float,
        max_retries: int,
    ) -> None:
        self._session = session
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries

    async def iter_rows(
        self,
        report_id: int,
        extraction_date: date | None,
    ) -> AsyncIterator[Any]:
        url = f"{self._base_url}/v1/reports/{report_id}/data"
        params: dict[str, str | int] = {"streaming": "true", "format": "json"}
        if extraction_date is not None:
            params["start_date"] = extraction_date.isoformat()
            params["end_date"] = extraction_date.isoformat()
        last_error: Exception | None = None

        for attempt in range(self._max_retries):
            yielded = False
            status_code: int | None = None
            request_started = perf_counter()
            with get_tracer(__name__).start_as_current_span(
                "gobi.report.request"
            ) as span:
                span.set_attribute("gobi.report_id", report_id)
                try:
                    request_timeout = aiohttp.ClientTimeout(
                        total=3600 if report_id == 188 else self._timeout_seconds,
                        connect=30,
                        sock_connect=30,
                        sock_read=self._timeout_seconds,
                    )
                    async with self._session.get(
                        url,
                        params=params,
                        headers={"Authorization": self._token},
                        timeout=request_timeout,
                    ) as response:
                        status_code = response.status
                        span.set_attribute(
                            "http.response.status_code",
                            response.status,
                        )
                        if response.status == 429 or response.status >= 500:
                            retry_after = response.headers.get("Retry-After")
                            await response.read()
                            if attempt + 1 < self._max_retries:
                                record_gobi_attempt(
                                    report_id,
                                    "retry",
                                    request_started,
                                    status_code,
                                )
                                span.set_attribute("nexus2.retry", True)
                                span.set_status(Status(StatusCode.ERROR))
                                delay = (
                                    float(retry_after)
                                    if retry_after and retry_after.isdigit()
                                    else min(2 ** (attempt + 1), 30)
                                )
                                await asyncio.sleep(delay)
                                continue
                        response.raise_for_status()
                        async for row in ijson.items_async(
                            response.content,
                            "item",
                        ):
                            yielded = True
                            yield row
                        record_gobi_attempt(
                            report_id,
                            "success",
                            request_started,
                            status_code,
                        )
                        return
                except (
                    aiohttp.ClientError,
                    asyncio.TimeoutError,
                    ijson.JSONError,
                ) as error:
                    last_error = error
                    record_gobi_attempt(
                        report_id,
                        "failure",
                        request_started,
                        status_code,
                    )
                    span.set_attribute("error.type", type(error).__name__)
                    span.set_status(Status(StatusCode.ERROR))
                    if yielded:
                        raise RuntimeError(
                            f"Resposta parcial do report {report_id}; execução interrompida "
                            "para evitar duplicar linhas ao tentar novamente."
                        ) from error
                    if attempt + 1 < self._max_retries:
                        await asyncio.sleep(min(2 ** (attempt + 1), 30))

        detail = (
            f"{type(last_error).__name__}: {last_error}"
            if last_error
            else "sem resposta"
        )
        detail = detail.replace(self._token, "[REDACTED]")
        raise RuntimeError(
            f"Falha ao extrair o report {report_id} após "
            f"{self._max_retries} tentativas: {detail}"
        ) from last_error


class GobiReportSource:
    def __init__(
        self,
        base_url: str,
        token: str,
        timeout_seconds: float,
        max_retries: int,
    ) -> None:
        if not token:
            raise RuntimeError(
                "GOBI_TOKEN não está configurado. Defina o token no .env local."
            )
        self._base_url = base_url
        self._token = token
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries

    @asynccontextmanager
    async def open(self) -> AsyncIterator[ReportReader]:
        timeout = aiohttp.ClientTimeout(
            total=self._timeout_seconds,
            connect=20,
            sock_connect=20,
            sock_read=self._timeout_seconds,
        )
        connector = aiohttp.TCPConnector(limit=1, keepalive_timeout=30)
        async with aiohttp.ClientSession(
            connector=connector,
            timeout=timeout,
        ) as session:
            yield GobiReportReader(
                session=session,
                base_url=self._base_url,
                token=self._token,
                timeout_seconds=self._timeout_seconds,
                max_retries=self._max_retries,
            )
