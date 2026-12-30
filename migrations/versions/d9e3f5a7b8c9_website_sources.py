"""website sources

Revision ID: d9e3f5a7b8c9
Revises: c8d2e4f6a7b8
Create Date: 2026-12-30 20:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd9e3f5a7b8c9'
down_revision: Union[str, Sequence[str], None] = 'c8d2e4f6a7b8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        'website_sources',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tenant_id', sa.Integer(), nullable=False),
        sa.Column('url', sa.String(300), nullable=False),
        sa.Column('exclude_paths', sa.JSON(), nullable=False),
        sa.Column('max_pages', sa.Integer(), nullable=False),
        sa.Column('every_hours', sa.Integer(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('last_error', sa.String(300), nullable=True),
        sa.Column('last_result', sa.JSON(), nullable=True),
        sa.Column('last_synced_at', TS, nullable=True),
        sa.Column('next_sync_at', TS, nullable=False),
        sa.Column('created_at', TS, nullable=False),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
    )
    op.create_index('ix_website_sources_tenant_id', 'website_sources', ['tenant_id'])


def downgrade() -> None:
    op.drop_table('website_sources')
