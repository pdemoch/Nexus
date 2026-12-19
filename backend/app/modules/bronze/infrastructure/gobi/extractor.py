from app.modules.bronze.application.extraction import ExtractionService
from app.modules.bronze.infrastructure.gobi.report_client import GobiReportSource
from app.core.settings import settings
from app.modules.bronze.infrastructure.storage.local_jsonl_artifact_writer import (
    JsonlArtifactWriter,
)


class GobiExtractor(ExtractionService):
    def __init__(self) -> None:
        source = GobiReportSource(
            base_url=settings.gobi_base_url,
            token=settings.gobi_token,
            timeout_seconds=settings.gobi_timeout_seconds,
            max_retries=settings.gobi_max_retries,
        )
        super().__init__(
            source=source,
            publisher_factory=JsonlArtifactWriter,
        )
