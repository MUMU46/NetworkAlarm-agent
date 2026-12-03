"""Immutable knowledge generations and parent/child units; no business-row changes."""
from alembic import op
from netops.storage.models import KnowledgeIndexVersion, KnowledgeUnit

revision = "002_knowledge_index"
down_revision = "001"
branch_labels = None
depends_on = None


def upgrade():
    KnowledgeIndexVersion.__table__.create(op.get_bind())
    KnowledgeUnit.__table__.create(op.get_bind())


def downgrade():
    raise RuntimeError("Preserve historical generations; review an explicit backed-up downgrade")
