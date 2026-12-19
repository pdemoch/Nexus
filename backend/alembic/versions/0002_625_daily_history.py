from datetime import timezone
from zoneinfo import ZoneInfo

from alembic import op
import sqlalchemy as sa

revision = "0002_625_daily_history"
down_revision = "0001_local_extraction_catalog"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    partitions = sa.table(
        "dataset_partitions",
        sa.column("report_id", sa.Integer()),
        sa.column("partition_key", sa.String()),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    current_partitions = bind.execute(
        sa.select(partitions).where(
            partitions.c.report_id == 625,
            partitions.c.partition_key == "current",
        )
    ).mappings().all()
    business_timezone = ZoneInfo("America/Sao_Paulo")
    for partition in current_partitions:
        updated_at = partition["updated_at"]
        if updated_at.tzinfo is None:
            updated_at = updated_at.replace(tzinfo=timezone.utc)
        daily_key = updated_at.astimezone(business_timezone).date().isoformat()
        existing = bind.execute(
            sa.select(partitions.c.report_id).where(
                partitions.c.report_id == 625,
                partitions.c.partition_key == daily_key,
            )
        ).first()
        if existing:
            raise RuntimeError(
                f"Não é possível migrar a partição current do report 625: "
                f"a partição {daily_key} já existe."
            )
        bind.execute(
            sa.update(partitions)
            .where(
                partitions.c.report_id == 625,
                partitions.c.partition_key == "current",
            )
            .values(partition_key=daily_key)
        )

    op.execute(
        sa.text(
            "UPDATE datasets "
            "SET retention_policy = 'daily_history', "
            "name = 'Snapshot diário — custo atual (625)' "
            "WHERE report_id = 625"
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    partitions = sa.table(
        "dataset_partitions",
        sa.column("report_id", sa.Integer()),
        sa.column("partition_key", sa.String()),
    )
    existing_partitions = bind.execute(
        sa.select(partitions).where(partitions.c.report_id == 625)
    ).mappings().all()
    if len(existing_partitions) > 1:
        raise RuntimeError(
            "Não é possível reverter o histórico diário do report 625 "
            "sem descartar partições."
        )
    if existing_partitions:
        bind.execute(
            sa.update(partitions)
            .where(
                partitions.c.report_id == 625,
                partitions.c.partition_key
                == existing_partitions[0]["partition_key"],
            )
            .values(partition_key="current")
        )

    op.execute(
        sa.text(
            "UPDATE datasets "
            "SET retention_policy = 'current', "
            "name = 'Snapshot — report 625' "
            "WHERE report_id = 625"
        )
    )
