"""reset grade ranges to the new defaults

The default ranges changed (config.json comment_bands: Bien from 46, Muy bien from 60,
Excelente from 80). Ranges saved on the Comentarios page override the defaults, so clear them
once: every existing database then uses the new defaults. Cards store no level, so their
levels follow at once. Ranges saved after this upgrade are kept as usual.

Revision ID: b7c1e4a92f03
Revises: e6d84062e762
Create Date: 2026-12-10 10:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "b7c1e4a92f03"
down_revision: str | None = "e6d84062e762"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("DELETE FROM bandminimum")


def downgrade() -> None:
    # The cleared ranges aren't kept anywhere; the startup backup holds the old database.
    pass
