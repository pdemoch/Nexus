from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.settings import business_today, settings
from app.modules.bronze.infrastructure.storage.local_jsonl_artifact_reader import (
    LocalJsonlArtifactReader,
)
from app.modules.planning.application.service import AnnualPlanningService


def get_annual_planning_service(
    db: Session = Depends(get_db),
) -> AnnualPlanningService:
    return AnnualPlanningService(
        session=db,
        artifact_reader=LocalJsonlArtifactReader(settings.data_dir),
        business_date=business_today(),
    )
