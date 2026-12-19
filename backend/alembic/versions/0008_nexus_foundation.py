from alembic import op
import sqlalchemy as sa


revision = "0008_nexus_foundation"
down_revision = "0007_monthly_partition_frequency"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "platform_user",
        sa.Column("user_key", sa.String(length=36), primary_key=True),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("full_name", sa.String(length=160), nullable=False),
        sa.Column("external_subject", sa.String(length=320), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("email", name="uq_platform_user_email"),
        sa.UniqueConstraint("external_subject", name="uq_platform_user_external_subject"),
    )

    op.create_table(
        "commercial_position",
        sa.Column("position_key", sa.String(length=36), primary_key=True),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.Column("parent_position_key", sa.String(length=36), nullable=True),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(
            ["parent_position_key"],
            ["commercial_position.position_key"],
            name="fk_commercial_position_parent",
        ),
        sa.UniqueConstraint("code", "valid_from", name="uq_commercial_position_code_vigency"),
    )
    op.create_index(
        "ix_commercial_position_parent",
        "commercial_position",
        ["parent_position_key", "valid_from", "valid_to"],
    )

    op.create_table(
        "commercial_person",
        sa.Column("person_key", sa.String(length=36), primary_key=True),
        sa.Column("user_key", sa.String(length=36), nullable=True),
        sa.Column("full_name", sa.String(length=160), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.ForeignKeyConstraint(
            ["user_key"],
            ["platform_user.user_key"],
            name="fk_commercial_person_user",
        ),
    )

    op.create_table(
        "commercial_person_position",
        sa.Column("assignment_key", sa.String(length=36), primary_key=True),
        sa.Column("person_key", sa.String(length=36), nullable=False),
        sa.Column("position_key", sa.String(length=36), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("delegated_from_key", sa.String(length=36), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["person_key"],
            ["commercial_person.person_key"],
            name="fk_person_position_person",
        ),
        sa.ForeignKeyConstraint(
            ["position_key"],
            ["commercial_position.position_key"],
            name="fk_person_position_position",
        ),
    )
    op.create_index(
        "ix_commercial_person_position_lookup",
        "commercial_person_position",
        ["person_key", "position_key", "valid_from", "valid_to"],
    )

    op.create_table(
        "mdm_product",
        sa.Column("product_key", sa.String(length=36), primary_key=True),
        sa.Column("sku", sa.String(length=80), nullable=False),
        sa.Column("description", sa.String(length=240), nullable=True),
        sa.Column("family", sa.String(length=120), nullable=True),
        sa.Column("base_unit", sa.String(length=20), nullable=True),
        sa.Column("lifecycle_status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("launch_date", sa.Date(), nullable=True),
        sa.Column("discontinuation_date", sa.Date(), nullable=True),
        sa.Column("mirror_product_key", sa.String(length=36), nullable=True),
        sa.Column("successor_product_key", sa.String(length=36), nullable=True),
        sa.ForeignKeyConstraint(
            ["mirror_product_key"],
            ["mdm_product.product_key"],
            name="fk_mdm_product_mirror",
        ),
        sa.ForeignKeyConstraint(
            ["successor_product_key"],
            ["mdm_product.product_key"],
            name="fk_mdm_product_successor",
        ),
        sa.UniqueConstraint("sku", name="uq_mdm_product_sku"),
    )

    op.create_table(
        "mdm_customer",
        sa.Column("customer_key", sa.String(length=36), primary_key=True),
        sa.Column("customer_code", sa.String(length=80), nullable=False),
        sa.Column("store_code", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("channel", sa.String(length=80), nullable=True),
        sa.Column("segment", sa.String(length=80), nullable=True),
        sa.Column("legal_entity_key", sa.String(length=36), nullable=True),
        sa.UniqueConstraint("customer_code", "store_code", name="uq_mdm_customer_account"),
    )

    op.create_table(
        "mdm_legal_entity",
        sa.Column("legal_entity_key", sa.String(length=36), primary_key=True),
        sa.Column("cnpj", sa.String(length=14), nullable=False),
        sa.Column("corporate_name", sa.String(length=240), nullable=False),
        sa.Column("trade_name", sa.String(length=240), nullable=True),
        sa.Column("city", sa.String(length=160), nullable=True),
        sa.Column("state", sa.String(length=2), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.UniqueConstraint("cnpj", name="uq_mdm_legal_entity_cnpj"),
    )
    op.create_foreign_key(
        "fk_mdm_customer_legal_entity",
        "mdm_customer",
        "mdm_legal_entity",
        ["legal_entity_key"],
        ["legal_entity_key"],
        ondelete="RESTRICT",
    )

    op.create_table(
        "commercial_portfolio_assignment",
        sa.Column("assignment_key", sa.String(length=36), primary_key=True),
        sa.Column("position_key", sa.String(length=36), nullable=False),
        sa.Column("customer_key", sa.String(length=36), nullable=False),
        sa.Column("legal_entity_key", sa.String(length=36), nullable=True),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["position_key"],
            ["commercial_position.position_key"],
            name="fk_portfolio_position",
        ),
        sa.ForeignKeyConstraint(
            ["customer_key"],
            ["mdm_customer.customer_key"],
            name="fk_portfolio_customer",
        ),
        sa.ForeignKeyConstraint(
            ["legal_entity_key"],
            ["mdm_legal_entity.legal_entity_key"],
            name="fk_portfolio_legal_entity",
        ),
    )
    op.create_index(
        "ix_commercial_portfolio_lookup",
        "commercial_portfolio_assignment",
        ["position_key", "customer_key", "valid_from", "valid_to"],
    )

    op.create_table(
        "mdm_calendar",
        sa.Column("date_key", sa.Date(), primary_key=True),
        sa.Column("month_key", sa.String(length=7), nullable=False),
        sa.Column("year_key", sa.Integer(), nullable=False),
        sa.Column("month_number", sa.Integer(), nullable=False),
        sa.Column("is_business_day", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("fiscal_year", sa.Integer(), nullable=False),
    )
    op.create_index("ix_mdm_calendar_month", "mdm_calendar", ["month_key"])

    op.create_table(
        "planning_cycle",
        sa.Column("cycle_key", sa.String(length=36), primary_key=True),
        sa.Column("reference_month", sa.String(length=7), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="draft"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("reference_month", name="uq_planning_cycle_month"),
    )

    op.create_table(
        "planning_cycle_step",
        sa.Column("step_key", sa.String(length=36), primary_key=True),
        sa.Column("cycle_key", sa.String(length=36), nullable=False),
        sa.Column("step_code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_by", sa.String(length=36), nullable=True),
        sa.ForeignKeyConstraint(
            ["cycle_key"],
            ["planning_cycle.cycle_key"],
            name="fk_cycle_step_cycle",
        ),
        sa.ForeignKeyConstraint(
            ["completed_by"],
            ["platform_user.user_key"],
            name="fk_cycle_step_user",
        ),
        sa.UniqueConstraint("cycle_key", "step_code", name="uq_cycle_step"),
    )

    op.create_table(
        "demand_layer",
        sa.Column("layer_key", sa.String(length=36), primary_key=True),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.UniqueConstraint("code", name="uq_demand_layer_code"),
    )

    op.create_table(
        "fact_demand_plan",
        sa.Column("plan_key", sa.String(length=36), primary_key=True),
        sa.Column("cycle_key", sa.String(length=36), nullable=False),
        sa.Column("layer_key", sa.String(length=36), nullable=False),
        sa.Column("scenario_key", sa.String(length=36), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("product_key", sa.String(length=36), nullable=False),
        sa.Column("customer_key", sa.String(length=36), nullable=False),
        sa.Column("month_key", sa.String(length=7), nullable=False),
        sa.Column("quantity_units", sa.Numeric(), nullable=False),
        sa.Column("unit_code", sa.String(length=20), nullable=False),
        sa.Column("p10_units", sa.Numeric(), nullable=True),
        sa.Column("p50_units", sa.Numeric(), nullable=True),
        sa.Column("p90_units", sa.Numeric(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="draft"),
        sa.Column("author_key", sa.String(length=36), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("model_run_key", sa.String(length=36), nullable=True),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["cycle_key"],
            ["planning_cycle.cycle_key"],
            name="fk_demand_plan_cycle",
        ),
        sa.ForeignKeyConstraint(
            ["layer_key"],
            ["demand_layer.layer_key"],
            name="fk_demand_plan_layer",
        ),
        sa.ForeignKeyConstraint(
            ["product_key"],
            ["mdm_product.product_key"],
            name="fk_demand_plan_product",
        ),
        sa.ForeignKeyConstraint(
            ["customer_key"],
            ["mdm_customer.customer_key"],
            name="fk_demand_plan_customer",
        ),
        sa.ForeignKeyConstraint(
            ["author_key"],
            ["platform_user.user_key"],
            name="fk_demand_plan_author",
        ),
        sa.UniqueConstraint(
            "cycle_key",
            "layer_key",
            "scenario_key",
            "version_number",
            "product_key",
            "customer_key",
            "month_key",
            name="uq_fact_demand_plan_cell",
        ),
    )
    op.create_index(
        "ix_fact_demand_plan_lookup",
        "fact_demand_plan",
        ["cycle_key", "month_key", "product_key", "customer_key", "layer_key"],
    )

    op.create_table(
        "fact_demand_adjustment",
        sa.Column("adjustment_key", sa.String(length=36), primary_key=True),
        sa.Column("plan_key", sa.String(length=36), nullable=True),
        sa.Column("cycle_key", sa.String(length=36), nullable=False),
        sa.Column("layer_from_key", sa.String(length=36), nullable=False),
        sa.Column("layer_to_key", sa.String(length=36), nullable=False),
        sa.Column("product_key", sa.String(length=36), nullable=False),
        sa.Column("customer_key", sa.String(length=36), nullable=True),
        sa.Column("month_key", sa.String(length=7), nullable=False),
        sa.Column("previous_quantity", sa.Numeric(), nullable=False),
        sa.Column("new_quantity", sa.Numeric(), nullable=False),
        sa.Column("difference_quantity", sa.Numeric(), nullable=False),
        sa.Column("input_level", sa.String(length=40), nullable=False),
        sa.Column("distribution_method", sa.String(length=40), nullable=True),
        sa.Column("locked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("author_key", sa.String(length=36), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["plan_key"],
            ["fact_demand_plan.plan_key"],
            name="fk_demand_adjustment_plan",
        ),
        sa.ForeignKeyConstraint(
            ["cycle_key"],
            ["planning_cycle.cycle_key"],
            name="fk_demand_adjustment_cycle",
        ),
        sa.ForeignKeyConstraint(
            ["layer_from_key"],
            ["demand_layer.layer_key"],
            name="fk_demand_adjustment_from",
        ),
        sa.ForeignKeyConstraint(
            ["layer_to_key"],
            ["demand_layer.layer_key"],
            name="fk_demand_adjustment_to",
        ),
        sa.ForeignKeyConstraint(
            ["product_key"],
            ["mdm_product.product_key"],
            name="fk_demand_adjustment_product",
        ),
        sa.ForeignKeyConstraint(
            ["customer_key"],
            ["mdm_customer.customer_key"],
            name="fk_demand_adjustment_customer",
        ),
        sa.ForeignKeyConstraint(
            ["author_key"],
            ["platform_user.user_key"],
            name="fk_demand_adjustment_author",
        ),
    )
    op.create_index(
        "ix_fact_demand_adjustment_lookup",
        "fact_demand_adjustment",
        ["cycle_key", "month_key", "product_key", "customer_key", "created_at"],
    )

    op.create_table(
        "platform_audit_event",
        sa.Column("event_key", sa.String(length=36), primary_key=True),
        sa.Column("actor_key", sa.String(length=36), nullable=True),
        sa.Column("entity_type", sa.String(length=80), nullable=False),
        sa.Column("entity_key", sa.String(length=36), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("before_json", sa.JSON(), nullable=True),
        sa.Column("after_json", sa.JSON(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_key"],
            ["platform_user.user_key"],
            name="fk_audit_event_actor",
        ),
    )
    op.create_index(
        "ix_platform_audit_event_entity",
        "platform_audit_event",
        ["entity_type", "entity_key", "created_at"],
    )


def downgrade() -> None:
    op.drop_table("platform_audit_event")
    op.drop_table("fact_demand_adjustment")
    op.drop_table("fact_demand_plan")
    op.drop_table("demand_layer")
    op.drop_table("planning_cycle_step")
    op.drop_table("planning_cycle")
    op.drop_table("mdm_calendar")
    op.drop_table("commercial_portfolio_assignment")
    op.drop_table("mdm_customer")
    op.drop_table("mdm_legal_entity")
    op.drop_table("mdm_product")
    op.drop_table("commercial_person_position")
    op.drop_table("commercial_person")
    op.drop_table("commercial_position")
    op.drop_table("platform_user")
