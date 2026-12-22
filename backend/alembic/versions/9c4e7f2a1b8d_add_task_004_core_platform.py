"""add auth, hazards, inspections, capa, and notifications tables

Revision ID: 9c4e7f2a1b8d
Revises: eccfbaa1a3da
Create Date: 2026-12-21 10:05:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "9c4e7f2a1b8d"
down_revision: Union[str, Sequence[str], None] = "eccfbaa1a3da"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # --- Extend users table with auth credentials, login timestamp, and role constraint ---
    op.add_column("users", sa.Column("password_hash", sa.String(length=255), nullable=True))
    op.add_column("users", sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE users SET role = 'employee' WHERE role = 'worker' OR role IS NULL")
    op.alter_column(
        "users",
        "role",
        existing_type=sa.String(length=50),
        server_default="employee",
        existing_nullable=False,
    )
    op.create_index(op.f("ix_users_site_id"), "users", ["site_id"], unique=False)
    op.create_check_constraint(
        "ck_users_role",
        "users",
        "role IN ('teamsource_admin', 'org_admin', 'hse_manager', 'hse_officer', 'supervisor', 'employee')",
    )

    # --- hazards ---
    op.create_table(
        "hazards",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=True),
        sa.Column("reported_by", sa.Uuid(), nullable=True),
        sa.Column("assigned_to", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("location", sa.String(length=300), nullable=False),
        sa.Column("category", sa.String(length=50), nullable=False),
        sa.Column("likelihood", sa.Integer(), nullable=False),
        sa.Column("severity", sa.Integer(), nullable=False),
        sa.Column("risk_score", sa.Integer(), nullable=False),
        sa.Column("risk_rating", sa.String(length=20), nullable=False),
        sa.Column("existing_controls", sa.Text(), nullable=True),
        sa.Column("recommended_mitigation", sa.Text(), nullable=True),
        sa.Column("residual_likelihood", sa.Integer(), nullable=True),
        sa.Column("residual_severity", sa.Integer(), nullable=True),
        sa.Column("residual_risk_score", sa.Integer(), nullable=True),
        sa.Column("residual_risk_rating", sa.String(length=20), nullable=True),
        sa.Column("review_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=30), server_default="open", nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "category IN ('physical', 'chemical', 'biological', 'ergonomic', 'psychosocial', 'electrical', 'mechanical', 'fire', 'environmental', 'working_at_height', 'other')",
            name="ck_hazards_category",
        ),
        sa.CheckConstraint(
            "risk_rating IN ('low', 'medium', 'high', 'critical')",
            name="ck_hazards_risk_rating",
        ),
        sa.CheckConstraint(
            "residual_risk_rating IS NULL OR residual_risk_rating IN ('low', 'medium', 'high', 'critical')",
            name="ck_hazards_residual_risk_rating",
        ),
        sa.CheckConstraint(
            "status IN ('open', 'assessed', 'mitigating', 'controlled', 'closed')",
            name="ck_hazards_status",
        ),
        sa.CheckConstraint("likelihood BETWEEN 1 AND 5", name="ck_hazards_likelihood"),
        sa.CheckConstraint("severity BETWEEN 1 AND 5", name="ck_hazards_severity"),
        sa.CheckConstraint("risk_score BETWEEN 1 AND 25", name="ck_hazards_risk_score"),
        sa.CheckConstraint(
            "residual_likelihood IS NULL OR residual_likelihood BETWEEN 1 AND 5",
            name="ck_hazards_residual_likelihood",
        ),
        sa.CheckConstraint(
            "residual_severity IS NULL OR residual_severity BETWEEN 1 AND 5",
            name="ck_hazards_residual_severity",
        ),
        sa.CheckConstraint(
            "residual_risk_score IS NULL OR residual_risk_score BETWEEN 1 AND 25",
            name="ck_hazards_residual_risk_score",
        ),
        sa.ForeignKeyConstraint(["assigned_to"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organisation_id"], ["organisations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reported_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_hazards_assigned_to"), "hazards", ["assigned_to"], unique=False)
    op.create_index(op.f("ix_hazards_category"), "hazards", ["category"], unique=False)
    op.create_index(op.f("ix_hazards_deleted_at"), "hazards", ["deleted_at"], unique=False)
    op.create_index("ix_hazards_org_rating", "hazards", ["organisation_id", "risk_rating"], unique=False)
    op.create_index("ix_hazards_org_status", "hazards", ["organisation_id", "status"], unique=False)
    op.create_index(op.f("ix_hazards_organisation_id"), "hazards", ["organisation_id"], unique=False)
    op.create_index(op.f("ix_hazards_reported_by"), "hazards", ["reported_by"], unique=False)
    op.create_index(op.f("ix_hazards_review_date"), "hazards", ["review_date"], unique=False)
    op.create_index(op.f("ix_hazards_risk_rating"), "hazards", ["risk_rating"], unique=False)
    op.create_index(op.f("ix_hazards_risk_score"), "hazards", ["risk_score"], unique=False)
    op.create_index(op.f("ix_hazards_site_id"), "hazards", ["site_id"], unique=False)
    op.create_index(op.f("ix_hazards_status"), "hazards", ["status"], unique=False)

    # --- inspections ---
    op.create_table(
        "inspections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=True),
        sa.Column("inspector_id", sa.Uuid(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("inspection_type", sa.String(length=40), nullable=False),
        sa.Column("scheduled_date", sa.Date(), nullable=False),
        sa.Column("completed_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=30), server_default="scheduled", nullable=False),
        sa.Column("overall_score", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("findings_summary", sa.Text(), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "inspection_type IN ('routine', 'audit', 'equipment', 'environmental', 'fire_safety', 'ppe', 'compliance', 'follow_up', 'other')",
            name="ck_inspections_type",
        ),
        sa.CheckConstraint(
            "status IN ('scheduled', 'in_progress', 'completed', 'cancelled')",
            name="ck_inspections_status",
        ),
        sa.CheckConstraint(
            "overall_score IS NULL OR (overall_score >= 0 AND overall_score <= 100)",
            name="ck_inspections_overall_score",
        ),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["inspector_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organisation_id"], ["organisations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_inspections_created_by"), "inspections", ["created_by"], unique=False)
    op.create_index(op.f("ix_inspections_deleted_at"), "inspections", ["deleted_at"], unique=False)
    op.create_index(op.f("ix_inspections_inspection_type"), "inspections", ["inspection_type"], unique=False)
    op.create_index(op.f("ix_inspections_inspector_id"), "inspections", ["inspector_id"], unique=False)
    op.create_index("ix_inspections_org_scheduled", "inspections", ["organisation_id", "scheduled_date"], unique=False)
    op.create_index("ix_inspections_org_status", "inspections", ["organisation_id", "status"], unique=False)
    op.create_index(op.f("ix_inspections_organisation_id"), "inspections", ["organisation_id"], unique=False)
    op.create_index(op.f("ix_inspections_scheduled_date"), "inspections", ["scheduled_date"], unique=False)
    op.create_index(op.f("ix_inspections_site_id"), "inspections", ["site_id"], unique=False)
    op.create_index(op.f("ix_inspections_status"), "inspections", ["status"], unique=False)

    # --- inspection_items ---
    op.create_table(
        "inspection_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("inspection_id", sa.Uuid(), nullable=False),
        sa.Column("category", sa.String(length=100), nullable=True),
        sa.Column("question", sa.String(length=500), nullable=False),
        sa.Column("result", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("is_non_conformity", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("order_index", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "result IN ('pending', 'pass', 'fail', 'na')",
            name="ck_inspection_items_result",
        ),
        sa.CheckConstraint(
            "severity IS NULL OR severity IN ('low', 'medium', 'high', 'critical')",
            name="ck_inspection_items_severity",
        ),
        sa.ForeignKeyConstraint(["inspection_id"], ["inspections.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organisation_id"], ["organisations.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_inspection_items_inspection_id"), "inspection_items", ["inspection_id"], unique=False)
    op.create_index(op.f("ix_inspection_items_organisation_id"), "inspection_items", ["organisation_id"], unique=False)

    # --- capa_actions ---
    op.create_table(
        "capa_actions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=True),
        sa.Column("incident_id", sa.Uuid(), nullable=True),
        sa.Column("hazard_id", sa.Uuid(), nullable=True),
        sa.Column("inspection_id", sa.Uuid(), nullable=True),
        sa.Column("inspection_item_id", sa.Uuid(), nullable=True),
        sa.Column("assigned_to", sa.Uuid(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("verified_by", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("action_type", sa.String(length=20), nullable=False),
        sa.Column("priority", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=30), server_default="open", nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("progress_percent", sa.Integer(), server_default="0", nullable=False),
        sa.Column("closure_notes", sa.Text(), nullable=True),
        sa.Column("closure_evidence", sa.Text(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("action_type IN ('corrective', 'preventive')", name="ck_capa_action_type"),
        sa.CheckConstraint("priority IN ('low', 'medium', 'high', 'critical')", name="ck_capa_priority"),
        sa.CheckConstraint(
            "status IN ('open', 'in_progress', 'pending_verification', 'closed', 'cancelled')",
            name="ck_capa_status",
        ),
        sa.CheckConstraint("progress_percent BETWEEN 0 AND 100", name="ck_capa_progress_percent"),
        sa.ForeignKeyConstraint(["assigned_to"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["hazard_id"], ["hazards.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["inspection_id"], ["inspections.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["inspection_item_id"], ["inspection_items.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organisation_id"], ["organisations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["verified_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_capa_actions_action_type"), "capa_actions", ["action_type"], unique=False)
    op.create_index(op.f("ix_capa_actions_assigned_to"), "capa_actions", ["assigned_to"], unique=False)
    op.create_index(op.f("ix_capa_actions_created_by"), "capa_actions", ["created_by"], unique=False)
    op.create_index(op.f("ix_capa_actions_deleted_at"), "capa_actions", ["deleted_at"], unique=False)
    op.create_index(op.f("ix_capa_actions_due_date"), "capa_actions", ["due_date"], unique=False)
    op.create_index(op.f("ix_capa_actions_hazard_id"), "capa_actions", ["hazard_id"], unique=False)
    op.create_index(op.f("ix_capa_actions_incident_id"), "capa_actions", ["incident_id"], unique=False)
    op.create_index(op.f("ix_capa_actions_inspection_id"), "capa_actions", ["inspection_id"], unique=False)
    op.create_index(op.f("ix_capa_actions_inspection_item_id"), "capa_actions", ["inspection_item_id"], unique=False)
    op.create_index("ix_capa_org_due_date", "capa_actions", ["organisation_id", "due_date"], unique=False)
    op.create_index("ix_capa_org_status", "capa_actions", ["organisation_id", "status"], unique=False)
    op.create_index(op.f("ix_capa_actions_organisation_id"), "capa_actions", ["organisation_id"], unique=False)
    op.create_index(op.f("ix_capa_actions_priority"), "capa_actions", ["priority"], unique=False)
    op.create_index(op.f("ix_capa_actions_site_id"), "capa_actions", ["site_id"], unique=False)
    op.create_index(op.f("ix_capa_actions_status"), "capa_actions", ["status"], unique=False)
    op.create_index(op.f("ix_capa_actions_verified_by"), "capa_actions", ["verified_by"], unique=False)

    # --- notifications ---
    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("notification_type", sa.String(length=40), nullable=False),
        sa.Column("severity", sa.String(length=20), server_default="info", nullable=False),
        sa.Column("entity_type", sa.String(length=40), nullable=True),
        sa.Column("entity_id", sa.Uuid(), nullable=True),
        sa.Column("is_read", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reminder_key", sa.String(length=160), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "notification_type IN ('incident_reported', 'incident_updated', 'hazard_high_risk', 'hazard_review_due', 'inspection_scheduled', 'inspection_non_conformity', 'capa_assigned', 'capa_due_soon', 'capa_overdue', 'capa_verification_needed', 'capa_closed', 'system')",
            name="ck_notifications_type",
        ),
        sa.CheckConstraint("severity IN ('info', 'warning', 'critical')", name="ck_notifications_severity"),
        sa.ForeignKeyConstraint(["organisation_id"], ["organisations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "reminder_key", name="uq_notifications_user_reminder"),
    )
    op.create_index(op.f("ix_notifications_is_read"), "notifications", ["is_read"], unique=False)
    op.create_index(op.f("ix_notifications_notification_type"), "notifications", ["notification_type"], unique=False)
    op.create_index(op.f("ix_notifications_organisation_id"), "notifications", ["organisation_id"], unique=False)
    op.create_index(op.f("ix_notifications_user_id"), "notifications", ["user_id"], unique=False)
    op.create_index("ix_notifications_user_read", "notifications", ["user_id", "is_read"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_notifications_user_read", table_name="notifications")
    op.drop_index(op.f("ix_notifications_user_id"), table_name="notifications")
    op.drop_index(op.f("ix_notifications_organisation_id"), table_name="notifications")
    op.drop_index(op.f("ix_notifications_notification_type"), table_name="notifications")
    op.drop_index(op.f("ix_notifications_is_read"), table_name="notifications")
    op.drop_table("notifications")

    op.drop_index(op.f("ix_capa_actions_verified_by"), table_name="capa_actions")
    op.drop_index(op.f("ix_capa_actions_status"), table_name="capa_actions")
    op.drop_index(op.f("ix_capa_actions_site_id"), table_name="capa_actions")
    op.drop_index(op.f("ix_capa_actions_priority"), table_name="capa_actions")
    op.drop_index(op.f("ix_capa_actions_organisation_id"), table_name="capa_actions")
    op.drop_index("ix_capa_org_status", table_name="capa_actions")
    op.drop_index("ix_capa_org_due_date", table_name="capa_actions")
    op.drop_index(op.f("ix_capa_actions_inspection_item_id"), table_name="capa_actions")
    op.drop_index(op.f("ix_capa_actions_inspection_id"), table_name="capa_actions")
    op.drop_index(op.f("ix_capa_actions_incident_id"), table_name="capa_actions")
    op.drop_index(op.f("ix_capa_actions_hazard_id"), table_name="capa_actions")
    op.drop_index(op.f("ix_capa_actions_due_date"), table_name="capa_actions")
    op.drop_index(op.f("ix_capa_actions_deleted_at"), table_name="capa_actions")
    op.drop_index(op.f("ix_capa_actions_created_by"), table_name="capa_actions")
    op.drop_index(op.f("ix_capa_actions_assigned_to"), table_name="capa_actions")
    op.drop_index(op.f("ix_capa_actions_action_type"), table_name="capa_actions")
    op.drop_table("capa_actions")

    op.drop_index(op.f("ix_inspection_items_organisation_id"), table_name="inspection_items")
    op.drop_index(op.f("ix_inspection_items_inspection_id"), table_name="inspection_items")
    op.drop_table("inspection_items")

    op.drop_index(op.f("ix_inspections_status"), table_name="inspections")
    op.drop_index(op.f("ix_inspections_site_id"), table_name="inspections")
    op.drop_index(op.f("ix_inspections_scheduled_date"), table_name="inspections")
    op.drop_index(op.f("ix_inspections_organisation_id"), table_name="inspections")
    op.drop_index("ix_inspections_org_status", table_name="inspections")
    op.drop_index("ix_inspections_org_scheduled", table_name="inspections")
    op.drop_index(op.f("ix_inspections_inspector_id"), table_name="inspections")
    op.drop_index(op.f("ix_inspections_inspection_type"), table_name="inspections")
    op.drop_index(op.f("ix_inspections_deleted_at"), table_name="inspections")
    op.drop_index(op.f("ix_inspections_created_by"), table_name="inspections")
    op.drop_table("inspections")

    op.drop_index(op.f("ix_hazards_status"), table_name="hazards")
    op.drop_index(op.f("ix_hazards_site_id"), table_name="hazards")
    op.drop_index(op.f("ix_hazards_risk_score"), table_name="hazards")
    op.drop_index(op.f("ix_hazards_risk_rating"), table_name="hazards")
    op.drop_index(op.f("ix_hazards_review_date"), table_name="hazards")
    op.drop_index(op.f("ix_hazards_reported_by"), table_name="hazards")
    op.drop_index(op.f("ix_hazards_organisation_id"), table_name="hazards")
    op.drop_index("ix_hazards_org_status", table_name="hazards")
    op.drop_index("ix_hazards_org_rating", table_name="hazards")
    op.drop_index(op.f("ix_hazards_deleted_at"), table_name="hazards")
    op.drop_index(op.f("ix_hazards_category"), table_name="hazards")
    op.drop_index(op.f("ix_hazards_assigned_to"), table_name="hazards")
    op.drop_table("hazards")

    op.drop_constraint("ck_users_role", "users", type_="check")
    op.drop_index(op.f("ix_users_site_id"), table_name="users")
    op.alter_column(
        "users",
        "role",
        existing_type=sa.String(length=50),
        server_default=None,
        existing_nullable=False,
    )
    op.drop_column("users", "last_login_at")
    op.drop_column("users", "password_hash")
