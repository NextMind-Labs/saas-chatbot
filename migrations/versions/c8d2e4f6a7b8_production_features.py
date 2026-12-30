"""jobs, widgets, webhooks, limits, audit, usage, answer cache

Revision ID: c8d2e4f6a7b8
Revises: b7c1d2e3f4a5
Create Date: 2026-12-30 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c8d2e4f6a7b8'
down_revision: Union[str, Sequence[str], None] = 'b7c1d2e3f4a5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TS = sa.DateTime(timezone=True)


def _tenant_fk():
    return sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE')


def upgrade() -> None:
    with op.batch_alter_table('tenants') as t:
        t.add_column(sa.Column('assistant_name', sa.String(80), nullable=False, server_default=''))
        t.add_column(sa.Column('welcome_message', sa.String(500), nullable=False, server_default=''))
        t.add_column(sa.Column('instructions', sa.Text(), nullable=False, server_default=''))
        t.add_column(sa.Column('support_contact', sa.String(200), nullable=False, server_default=''))
        t.add_column(sa.Column('max_documents', sa.Integer(), nullable=False, server_default='200'))
        t.add_column(sa.Column('max_storage_mb', sa.Integer(), nullable=False, server_default='500'))
        t.add_column(sa.Column('monthly_messages', sa.Integer(), nullable=False, server_default='2000'))
        t.add_column(sa.Column('kb_version', sa.Integer(), nullable=False, server_default='0'))

    with op.batch_alter_table('users') as t:
        t.add_column(sa.Column('token_version', sa.Integer(), nullable=False, server_default='0'))

    with op.batch_alter_table('api_keys') as t:
        # Existing keys could only read tenant info; they get chat and nothing more.
        t.add_column(sa.Column('scopes', sa.JSON(), nullable=False, server_default='["chat"]'))
        t.add_column(sa.Column('expires_at', TS, nullable=True))
        t.add_column(sa.Column('last_used_at', TS, nullable=True))

    with op.batch_alter_table('documents') as t:
        t.add_column(sa.Column('external_id', sa.String(200), nullable=True))
        t.create_unique_constraint('uq_documents_tenant_external', ['tenant_id', 'external_id'])

    with op.batch_alter_table('conversations') as t:
        t.add_column(sa.Column('channel', sa.String(20), nullable=False, server_default='dashboard'))
        t.add_column(sa.Column('external_user_id', sa.String(120), nullable=True))
        t.create_index('ix_conversations_external_user_id', ['external_user_id'])

    with op.batch_alter_table('messages') as t:
        t.add_column(sa.Column('grounded', sa.Boolean(), nullable=True))
        t.add_column(sa.Column('feedback', sa.Integer(), nullable=True))
        t.add_column(sa.Column('latency_ms', sa.Integer(), nullable=True))
        t.create_index('ix_messages_tenant_created', ['tenant_id', 'created_at'])

    op.create_table(
        'jobs',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tenant_id', sa.Integer(), nullable=False),
        sa.Column('type', sa.String(40), nullable=False),
        sa.Column('resource_id', sa.Integer(), nullable=False),
        sa.Column('payload', sa.JSON(), nullable=True),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('attempts', sa.Integer(), nullable=False),
        sa.Column('last_error', sa.Text(), nullable=True),
        sa.Column('run_after', TS, nullable=False),
        sa.Column('heartbeat_at', TS, nullable=True),
        sa.Column('created_at', TS, nullable=False),
        sa.Column('finished_at', TS, nullable=True),
        _tenant_fk(),
    )
    op.create_index('ix_jobs_tenant_id', 'jobs', ['tenant_id'])
    op.create_index('ix_jobs_pick', 'jobs', ['status', 'run_after'])
    op.create_index('ix_jobs_resource', 'jobs', ['type', 'resource_id'])

    op.create_table(
        'rate_limits',
        sa.Column('key', sa.String(64), primary_key=True),
        sa.Column('count', sa.Integer(), nullable=False),
        sa.Column('expires_at', TS, nullable=False),
    )
    op.create_index('ix_rate_limits_expires_at', 'rate_limits', ['expires_at'])

    op.create_table(
        'usage_counters',
        sa.Column('tenant_id', sa.Integer(), primary_key=True),
        sa.Column('period', sa.String(7), primary_key=True),
        sa.Column('messages', sa.Integer(), nullable=False),
        sa.Column('prompt_tokens', sa.Integer(), nullable=False),
        sa.Column('output_tokens', sa.Integer(), nullable=False),
        _tenant_fk(),
    )

    op.create_table(
        'audit_logs',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tenant_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('action', sa.String(60), nullable=False),
        sa.Column('target', sa.String(255), nullable=True),
        sa.Column('ip', sa.String(64), nullable=True),
        sa.Column('created_at', TS, nullable=False),
        _tenant_fk(),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
    )
    op.create_index('ix_audit_tenant_created', 'audit_logs', ['tenant_id', 'created_at'])

    op.create_table(
        'answer_cache',
        sa.Column('key', sa.String(64), primary_key=True),
        sa.Column('tenant_id', sa.Integer(), nullable=False),
        sa.Column('answer', sa.Text(), nullable=False),
        sa.Column('sources', sa.JSON(), nullable=False),
        sa.Column('model', sa.String(100), nullable=True),
        sa.Column('created_at', TS, nullable=False),
        _tenant_fk(),
    )
    op.create_index('ix_answer_cache_tenant_id', 'answer_cache', ['tenant_id'])
    op.create_index('ix_answer_cache_created_at', 'answer_cache', ['created_at'])

    op.create_table(
        'widgets',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tenant_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('public_key', sa.String(60), nullable=False, unique=True),
        sa.Column('allowed_origins', sa.JSON(), nullable=False),
        sa.Column('title', sa.String(80), nullable=False),
        sa.Column('color', sa.String(7), nullable=False),
        sa.Column('show_sources', sa.Boolean(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', TS, nullable=False),
        _tenant_fk(),
    )
    op.create_index('ix_widgets_tenant_id', 'widgets', ['tenant_id'])

    op.create_table(
        'webhook_endpoints',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tenant_id', sa.Integer(), nullable=False),
        sa.Column('url', sa.String(500), nullable=False),
        sa.Column('events', sa.JSON(), nullable=False),
        sa.Column('secret_salt', sa.String(32), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('last_status', sa.String(200), nullable=True),
        sa.Column('created_at', TS, nullable=False),
        _tenant_fk(),
    )
    op.create_index('ix_webhook_endpoints_tenant_id', 'webhook_endpoints', ['tenant_id'])


def downgrade() -> None:
    for table in ('webhook_endpoints', 'widgets', 'answer_cache', 'audit_logs',
                  'usage_counters', 'rate_limits', 'jobs'):
        op.drop_table(table)
    with op.batch_alter_table('messages') as t:
        t.drop_index('ix_messages_tenant_created')
        for column in ('grounded', 'feedback', 'latency_ms'):
            t.drop_column(column)
    with op.batch_alter_table('conversations') as t:
        t.drop_index('ix_conversations_external_user_id')
        t.drop_column('external_user_id')
        t.drop_column('channel')
    with op.batch_alter_table('documents') as t:
        t.drop_constraint('uq_documents_tenant_external', type_='unique')
        t.drop_column('external_id')
    with op.batch_alter_table('api_keys') as t:
        for column in ('scopes', 'expires_at', 'last_used_at'):
            t.drop_column(column)
    with op.batch_alter_table('users') as t:
        t.drop_column('token_version')
    with op.batch_alter_table('tenants') as t:
        for column in ('assistant_name', 'welcome_message', 'instructions', 'support_contact',
                       'max_documents', 'max_storage_mb', 'monthly_messages', 'kb_version'):
            t.drop_column(column)
