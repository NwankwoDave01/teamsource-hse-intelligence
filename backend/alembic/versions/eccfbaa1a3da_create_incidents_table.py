"""create incidents table

Revision ID: eccfbaa1a3da
Revises: 3289bccc5c51
Create Date: 2026-12-03 09:10:12.231468

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'eccfbaa1a3da'
down_revision: Union[str, Sequence[str], None] = '3289bccc5c51'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'incidents',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('organisation_id', sa.Uuid(), nullable=False),
        sa.Column('site_id', sa.Uuid(), nullable=True),
        sa.Column('reported_by', sa.Uuid(), nullable=True),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('location', sa.String(length=300), nullable=False),
        sa.Column('incident_type', sa.String(length=50), nullable=False),
        sa.Column('severity', sa.String(length=20), nullable=False),
        sa.Column('incident_datetime', sa.DateTime(timezone=True), nullable=False),
        sa.Column('status', sa.String(length=30), server_default='reported', nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint(
            "incident_type IN ('injury', 'near_miss', 'property_damage', 'environmental_incident', 'unsafe_act', 'unsafe_condition', 'fire_or_explosion', 'equipment_failure', 'other')",
            name='ck_incidents_incident_type',
        ),
        sa.CheckConstraint(
            "severity IN ('low', 'medium', 'high', 'critical')",
            name='ck_incidents_severity',
        ),
        sa.CheckConstraint(
            "status IN ('reported', 'under_investigation', 'resolved', 'closed')",
            name='ck_incidents_status',
        ),
        sa.ForeignKeyConstraint(['organisation_id'], ['organisations.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['reported_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['site_id'], ['sites.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_incidents_deleted_at'), 'incidents', ['deleted_at'], unique=False)
    op.create_index(op.f('ix_incidents_incident_datetime'), 'incidents', ['incident_datetime'], unique=False)
    op.create_index(op.f('ix_incidents_incident_type'), 'incidents', ['incident_type'], unique=False)
    op.create_index('ix_incidents_org_incident_datetime', 'incidents', ['organisation_id', 'incident_datetime'], unique=False)
    op.create_index('ix_incidents_org_severity', 'incidents', ['organisation_id', 'severity'], unique=False)
    op.create_index('ix_incidents_org_status', 'incidents', ['organisation_id', 'status'], unique=False)
    op.create_index(op.f('ix_incidents_organisation_id'), 'incidents', ['organisation_id'], unique=False)
    op.create_index(op.f('ix_incidents_reported_by'), 'incidents', ['reported_by'], unique=False)
    op.create_index(op.f('ix_incidents_severity'), 'incidents', ['severity'], unique=False)
    op.create_index(op.f('ix_incidents_site_id'), 'incidents', ['site_id'], unique=False)
    op.create_index(op.f('ix_incidents_status'), 'incidents', ['status'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_incidents_status'), table_name='incidents')
    op.drop_index(op.f('ix_incidents_site_id'), table_name='incidents')
    op.drop_index(op.f('ix_incidents_severity'), table_name='incidents')
    op.drop_index(op.f('ix_incidents_reported_by'), table_name='incidents')
    op.drop_index(op.f('ix_incidents_organisation_id'), table_name='incidents')
    op.drop_index('ix_incidents_org_status', table_name='incidents')
    op.drop_index('ix_incidents_org_severity', table_name='incidents')
    op.drop_index('ix_incidents_org_incident_datetime', table_name='incidents')
    op.drop_index(op.f('ix_incidents_incident_type'), table_name='incidents')
    op.drop_index(op.f('ix_incidents_incident_datetime'), table_name='incidents')
    op.drop_index(op.f('ix_incidents_deleted_at'), table_name='incidents')
    op.drop_table('incidents')
