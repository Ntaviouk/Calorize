"""product estimated flag and source url

Revision ID: 0002_product_estimated
Revises: 0001_initial
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_product_estimated"
down_revision: Union[str, Sequence[str], None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("products", sa.Column("estimated", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("products", sa.Column("source_url", sa.String(length=1024), nullable=True))


def downgrade() -> None:
    op.drop_column("products", "source_url")
    op.drop_column("products", "estimated")
