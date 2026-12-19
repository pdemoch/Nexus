from app.api.v1.schemas import RunCreate
from app.modules.bronze.application.catalog import DATASETS


def test_catalog_contains_the_requested_reports_and_policies():
    by_id = {dataset.report_id: dataset for dataset in DATASETS}

    assert set(by_id) == {
        589, 617, 619, 590, 596, 595, 592, 150,
        152, 614, 188, 624, 625, 611, 591, 629,
    }
    assert 558 not in by_id
    assert all(by_id[report_id].extraction_mode == "date" for report_id in {
        589, 617, 619, 590, 596, 595, 592, 150, 629,
    })
    assert by_id[624].retention_policy == "daily_history"
    assert by_id[625].retention_policy == "daily_history"
    assert by_id[629].name == "Vendas do site Linea"
    assert by_id[629].retention_policy == "history"
    assert all(
        by_id[report_id].retention_policy == "current"
        for report_id in {152, 614, 188, 611, 591}
    )
    assert RunCreate(report_ids=list(by_id)).report_ids == list(by_id)
