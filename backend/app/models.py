from datetime import date, datetime
from typing import Any

from geoalchemy2 import Geography, WKBElement
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Place(Base):
    __tablename__ = "places"
    __table_args__ = (
        UniqueConstraint("source", "source_id", name="uq_places_source_source_id"),
        UniqueConstraint("osm_type", "osm_id", name="uq_places_osm_type_osm_id"),
        CheckConstraint("source IN ('osm', 'overture')", name="ck_places_source"),
        CheckConstraint(
            "(source = 'osm') = (osm_type IS NOT NULL AND osm_id IS NOT NULL)"
            " AND (osm_type IS NULL) = (osm_id IS NULL)",
            name="ck_places_osm_id",
        ),
        Index("ix_places_geom", "geom", postgresql_using="gist"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    # Each import only ever writes the places of its own source.
    source: Mapped[str] = mapped_column(Text)
    source_id: Mapped[str] = mapped_column(Text)  # "node/123" for OSM
    # When the object was last edited in OSM. Overture only knows when the data was delivered.
    source_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    osm_type: Mapped[str | None] = mapped_column(Text)
    osm_id: Mapped[int | None] = mapped_column(BigInteger)

    # The OSM "name" tag, or the first available translation when it is missing.
    name: Mapped[str | None] = mapped_column(Text)
    name_az: Mapped[str | None] = mapped_column(Text)
    name_ru: Mapped[str | None] = mapped_column(Text)
    name_en: Mapped[str | None] = mapped_column(Text)

    category: Mapped[str] = mapped_column(Text)
    raw_tags: Mapped[dict[str, Any]] = mapped_column(JSONB)
    geom: Mapped[WKBElement | str] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False)
    )

    address: Mapped[str | None] = mapped_column(Text)
    opening_hours: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(Text)
    website: Mapped[str | None] = mapped_column(Text)
    # What the place's own source doesn't know, and who does, such as
    # {"phone": {"value": "+994...", "source": "overture", "source_id": "..."}}
    filled_contacts: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb")
    )
    # Known values only, such as {"wifi": true}. A missing key means unknown.
    attributes: Mapped[dict[str, bool]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PlaceFact(Base):
    """What a source outside OSM says about a place. The OSM import never touches these rows."""

    __tablename__ = "place_facts"
    __table_args__ = (
        CheckConstraint(
            "confidence IN ('high', 'medium', 'low')", name="ck_place_facts_confidence"
        ),
        CheckConstraint("method IN ('web_catalog', 'manual')", name="ck_place_facts_method"),
    )

    # The primary key allows one fact per place and attribute. It also serves lookups by place.
    place_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("places.id", ondelete="CASCADE"), primary_key=True
    )
    attribute: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[bool]
    source_url: Mapped[str] = mapped_column(Text)
    source_type: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[str] = mapped_column(Text)
    checked_at: Mapped[date]
    method: Mapped[str] = mapped_column(Text)


class PlaceCheck(Base):
    """What a person found out: the place exists, or it has closed."""

    __tablename__ = "place_checks"
    __table_args__ = (
        CheckConstraint("status IN ('open', 'closed')", name="ck_place_checks_status"),
    )

    place_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("places.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[str] = mapped_column(Text)
    checked_at: Mapped[date]
    note: Mapped[str | None] = mapped_column(Text)
