"""Phase 3 foundation schema (all 20 canonical Nexora AI tables).

Revision ID: 0001_phase3_foundation
Revises:
Create Date: 2026-12-22
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.db import models  # noqa: F401
from app.db.base import Base

revision: str = "0001_phase3_foundation"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)
    # Enforce partial unique index on active LLM config per workspace on PostgreSQL.
    if bind.dialect.name == "postgresql":
        op.execute(
            sa.text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_llm_configs_active_workspace "
                "ON llm_configs (workspace_id) WHERE is_active = true"
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(sa.text("DROP INDEX IF EXISTS uq_llm_configs_active_workspace"))
    Base.metadata.drop_all(bind=bind, checkfirst=True)
