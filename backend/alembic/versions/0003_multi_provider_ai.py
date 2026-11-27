"""multi-provider AI (Anthropic / Gemini)

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-28 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0003'
down_revision: Union[str, None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('users') as batch_op:
        batch_op.add_column(sa.Column('gemini_key_enc', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('gemini_key_hint', sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column('ai_provider', sa.String(length=16), nullable=True))
        batch_op.alter_column('ai_model', existing_type=sa.String(length=64), nullable=True)
    with op.batch_alter_table('chat_messages') as batch_op:
        batch_op.add_column(sa.Column('provider', sa.String(length=16), nullable=True))
    # existing data is all Anthropic
    op.execute("UPDATE users SET ai_provider = 'anthropic' WHERE anthropic_key_enc IS NOT NULL")
    op.execute("UPDATE users SET ai_model = NULL WHERE anthropic_key_enc IS NULL")
    op.execute("UPDATE chat_messages SET provider = 'anthropic'")


def downgrade() -> None:
    op.execute("UPDATE users SET ai_model = 'claude-opus-5-5' WHERE ai_model IS NULL")
    with op.batch_alter_table('chat_messages') as batch_op:
        batch_op.drop_column('provider')
    with op.batch_alter_table('users') as batch_op:
        batch_op.alter_column('ai_model', existing_type=sa.String(length=64), nullable=False)
        batch_op.drop_column('ai_provider')
        batch_op.drop_column('gemini_key_hint')
        batch_op.drop_column('gemini_key_enc')
