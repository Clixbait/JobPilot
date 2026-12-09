"""demo accounts

Revision ID: 0004_demo_accounts
Revises: 0003_resumes_reconnect
Create Date: 2026-12-09 16:10:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0004_demo_accounts'
down_revision: str | None = '0003_resumes_reconnect'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('is_demo', sa.Boolean(), server_default=sa.false(), nullable=False))
        batch_op.create_index(batch_op.f('ix_users_is_demo'), ['is_demo'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_users_is_demo'))
        batch_op.drop_column('is_demo')
