"""answers written by the team, contact requests, two-step login, widget starters

Revision ID: e2f4a6b8c0d1
Revises: d9e3f5a7b8c9
Create Date: 2026-12-30 20:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'e2f4a6b8c0d1'
down_revision: Union[str, Sequence[str], None] = 'd9e3f5a7b8c9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    with op.batch_alter_table('users') as t:
        t.add_column(sa.Column('mfa_enabled', sa.Boolean(), nullable=False, server_default=sa.false()))
        t.add_column(sa.Column('mfa_salt', sa.String(32), nullable=True))
        t.add_column(sa.Column('mfa_last_step', sa.Integer(), nullable=False, server_default='0'))
    with op.batch_alter_table('messages') as t:
        t.add_column(sa.Column('resolved', sa.Boolean(), nullable=False, server_default=sa.false()))
    with op.batch_alter_table('widgets') as t:
        t.add_column(sa.Column('starters', sa.JSON(), nullable=False, server_default='[]'))
        t.add_column(sa.Column('collect_leads', sa.Boolean(), nullable=False, server_default=sa.true()))

    op.create_table(
        'qa_entries',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tenant_id', sa.Integer(), nullable=False),
        sa.Column('question', sa.String(500), nullable=False),
        sa.Column('answer', sa.Text(), nullable=False),
        sa.Column('updated_at', TS, nullable=False),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
    )
    op.create_index('ix_qa_entries_tenant_id', 'qa_entries', ['tenant_id'])

    op.create_table(
        'leads',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tenant_id', sa.Integer(), nullable=False),
        sa.Column('conversation_id', sa.Integer(), nullable=True),
        sa.Column('name', sa.String(120), nullable=False),
        sa.Column('contact', sa.String(200), nullable=False),
        sa.Column('note', sa.String(1000), nullable=False),
        sa.Column('is_done', sa.Boolean(), nullable=False),
        sa.Column('created_at', TS, nullable=False),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['conversation_id'], ['conversations.id'], ondelete='SET NULL'),
    )
    op.create_index('ix_leads_tenant_id', 'leads', ['tenant_id'])


def downgrade() -> None:
    op.drop_table('leads')
    op.drop_table('qa_entries')
    with op.batch_alter_table('widgets') as t:
        t.drop_column('collect_leads')
        t.drop_column('starters')
    with op.batch_alter_table('messages') as t:
        t.drop_column('resolved')
    with op.batch_alter_table('users') as t:
        for column in ('mfa_last_step', 'mfa_salt', 'mfa_enabled'):
            t.drop_column(column)
