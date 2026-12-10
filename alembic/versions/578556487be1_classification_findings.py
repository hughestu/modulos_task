"""classification findings

Revision ID: 578556487be1
Revises: 4b1e9c2d7a30
Create Date: 2026-12-10 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "578556487be1"
down_revision: str | Sequence[str] | None = "4b1e9c2d7a30"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Server defaults let existing rows take the not-null columns.
    with op.batch_alter_table("classification") as batch_op:
        batch_op.add_column(
            sa.Column(
                "outcome",
                sa.Enum(
                    "HIGH_RISK",
                    "NOT_HIGH_RISK",
                    "PROHIBITED",
                    "OUT_OF_SCOPE",
                    name="outcome",
                ),
                nullable=False,
                server_default="NOT_HIGH_RISK",
            )
        )
        batch_op.add_column(
            sa.Column(
                "needs_review",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.add_column(
            sa.Column("review_reasons", sa.JSON(), nullable=False, server_default="[]")
        )
        batch_op.add_column(
            sa.Column(
                "missing_information", sa.JSON(), nullable=False, server_default="[]"
            )
        )
        batch_op.add_column(
            sa.Column("citations", sa.JSON(), nullable=False, server_default="[]")
        )
        batch_op.add_column(sa.Column("findings", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("lookups", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("model_turns", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("input_tokens", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("output_tokens", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("latency_ms", sa.Integer(), nullable=True))

    # `RiskLevel` names are a subset of `Outcome` names.
    op.execute("UPDATE classification SET outcome = risk")


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("classification") as batch_op:
        batch_op.drop_column("latency_ms")
        batch_op.drop_column("output_tokens")
        batch_op.drop_column("input_tokens")
        batch_op.drop_column("model_turns")
        batch_op.drop_column("lookups")
        batch_op.drop_column("findings")
        batch_op.drop_column("citations")
        batch_op.drop_column("missing_information")
        batch_op.drop_column("review_reasons")
        batch_op.drop_column("needs_review")
        batch_op.drop_column("outcome")
