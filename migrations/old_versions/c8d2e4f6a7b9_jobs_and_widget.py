"""ingestion jobs, widget sessions, api key origins

Revision ID: c8d2e4f6a7b9
Revises: b7c1d2e3f4a5
Create Date: 2026-12-18 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c8d2e4f6a7b9'
down_revision: Union[str, Sequence[str], None] = 'b7c1d2e3f4a5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'ingestion_jobs',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tenant_id', sa.Integer(), nullable=False),
        sa.Column('document_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('max_attempts', sa.Integer(), nullable=False, server_default='3'),
        sa.Column('run_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('locked_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('locked_by', sa.String(100), nullable=True),
        sa.Column('last_error', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['document_id'], ['documents.id'], ondelete='CASCADE'),
    )
    op.create_index('ix_ingestion_jobs_id', 'ingestion_jobs', ['id'])
    op.create_index('ix_ingestion_jobs_tenant_id', 'ingestion_jobs', ['tenant_id'])
    op.create_index('ix_ingestion_jobs_document_id', 'ingestion_jobs', ['document_id'])
    op.create_index('ix_ingestion_jobs_status_run_at', 'ingestion_jobs', ['status', 'run_at'])

    op.add_column('conversations', sa.Column('external_id', sa.String(64), nullable=True))
    op.create_index('ix_conversations_tenant_external', 'conversations', ['tenant_id', 'external_id'])

    op.add_column('api_keys', sa.Column('allowed_origins', sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column('api_keys', 'allowed_origins')
    op.drop_index('ix_conversations_tenant_external', table_name='conversations')
    op.drop_column('conversations', 'external_id')
    op.drop_table('ingestion_jobs')
