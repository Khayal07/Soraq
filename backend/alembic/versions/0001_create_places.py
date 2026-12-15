"""create places

Revision ID: 0001
Revises:
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.create_table(
        "places",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("osm_type", sa.Text(), nullable=False),
        sa.Column("osm_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.Text()),
        sa.Column("name_az", sa.Text()),
        sa.Column("name_ru", sa.Text()),
        sa.Column("name_en", sa.Text()),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("raw_tags", postgresql.JSONB(), nullable=False),
        sa.Column(
            "geom",
            Geography(geometry_type="POINT", srid=4326, spatial_index=False),
            nullable=False,
        ),
        sa.Column("address", sa.Text()),
        sa.Column("opening_hours", sa.Text()),
        sa.Column("phone", sa.Text()),
        sa.Column("website", sa.Text()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("osm_type", "osm_id", name="uq_places_osm_type_osm_id"),
    )
    op.create_index("ix_places_geom", "places", ["geom"], postgresql_using="gist")


def downgrade() -> None:
    # The postgis extension stays: other objects in the database may depend on it.
    op.drop_table("places")
