"""Phase 1 business schema. Frozen with this initial release."""

from alembic import op

from netops.storage.models import Base

revision = "001"
down_revision = None


def upgrade():
    Base.metadata.create_all(op.get_bind())
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")


def downgrade():
    raise RuntimeError("Destructive downgrade disabled; back up and review an explicit migration")
