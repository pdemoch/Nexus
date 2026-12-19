from datetime import date
from pathlib import Path

import pytest

from app.modules.bronze.application.datasets import (
    DatasetInfo,
    DatasetQueryService,
    InvalidPartitionSelection,
    PartitionInfo,
)


class FakeDatasetRepository:
    def __init__(self):
        self.datasets = {
            150: DatasetInfo(150, "Pedidos", "date", "history", "Report 150"),
            152: DatasetInfo(152, "Produtos", "snapshot", "current", "Report 152"),
        }
        self.partitions = {
            150: [
                PartitionInfo(
                    report_id=150,
                    partition_key="2021-01-01",
                    artifact_path="report=150/date=2021-01-01.jsonl.gz",
                    row_count=3,
                    source_bytes=0,
                    artifact_bytes=1,
                    schema_json={"id": ["integer"]},
                )
            ],
            152: [],
        }
        self.requested_range = None

    def list_overviews(self):
        return []

    def get_dataset(self, report_id):
        return self.datasets.get(report_id)

    def get_partitions(self, report_id, start_key, end_key):
        self.requested_range = (start_key, end_key)
        partitions = self.partitions[report_id]
        if start_key and end_key:
            return [
                partition
                for partition in partitions
                if start_key <= partition.partition_key <= end_key
            ]
        return partitions


class FakeArtifactReader:
    def __init__(self):
        self.read_count = 0

    def iter_records(self, _artifact_path):
        for value in (1, 2, 3):
            self.read_count += 1
            yield {"id": value}


class FakeExcelExporter:
    def export(self, _report_id, _partitions, _columns):
        return Path("export.xlsx")


def _service(repository, reader=None):
    return DatasetQueryService(
        repository=repository,
        artifact_reader=reader or FakeArtifactReader(),
        excel_exporter=FakeExcelExporter(),
    )


def test_preview_streams_only_the_requested_page_after_offset():
    repository = FakeDatasetRepository()
    reader = FakeArtifactReader()
    service = _service(repository, reader)

    preview = service.preview(
        report_id=150,
        start_date=date(2021, 1, 1),
        end_date=date(2021, 1, 1),
        offset=1,
        limit=1,
    )

    assert repository.requested_range == ("2021-01-01", "2021-01-01")
    assert preview.total_rows == 3
    assert preview.rows[0].data == {"id": 2}
    assert reader.read_count == 2


@pytest.mark.parametrize(
    ("report_id", "start_date", "end_date"),
    [
        (150, None, None),
        (152, date(2021, 1, 1), date(2021, 1, 1)),
        (150, date(2021, 1, 2), date(2021, 1, 1)),
    ],
)
def test_preview_rejects_invalid_partition_selection(
    report_id,
    start_date,
    end_date,
):
    service = _service(FakeDatasetRepository())

    with pytest.raises(InvalidPartitionSelection):
        service.preview(report_id, start_date, end_date, offset=0, limit=50)
