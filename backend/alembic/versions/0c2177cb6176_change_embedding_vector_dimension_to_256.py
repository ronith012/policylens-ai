"""change embedding vector dimension to 256 (static embedding model)

Revision ID: 0c2177cb6176
Revises: 27d024e9ce18
Create Date: 2026-11-29 11:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import pgvector.sqlalchemy


# revision identifiers, used by Alembic.
revision: str = '0c2177cb6176'
down_revision: Union[str, Sequence[str], None] = '27d024e9ce18'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Switching from an ONNX transformer embedding model (384-dim) to a
    # static model (256-dim) to fit Render's free-tier 512MB web service —
    # see backend/app/services/embeddings.py. No existing row has ever
    # successfully reached status="ready" with real embeddings (every
    # ingestion job up to this point OOM-killed the process before
    # committing), so there's nothing to re-embed; truncate rather than
    # try to resize in place.
    op.execute("TRUNCATE TABLE policy_clause_embedding")
    op.alter_column('policy_clause_embedding', 'embedding',
               existing_type=pgvector.sqlalchemy.vector.VECTOR(dim=384),
               type_=pgvector.sqlalchemy.vector.VECTOR(dim=256),
               existing_nullable=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("TRUNCATE TABLE policy_clause_embedding")
    op.alter_column('policy_clause_embedding', 'embedding',
               existing_type=pgvector.sqlalchemy.vector.VECTOR(dim=256),
               type_=pgvector.sqlalchemy.vector.VECTOR(dim=384),
               existing_nullable=False)
