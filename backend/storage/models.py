from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.storage.db import Base


class SourceFile(Base):
    __tablename__ = "source_files"

    file_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    faculty: Mapped[str] = mapped_column(Text, nullable=False)
    faculty_slug: Mapped[str] = mapped_column(String(128), nullable=False)
    education_level: Mapped[str] = mapped_column(Text, nullable=False)
    group_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    local_filename: Mapped[str | None] = mapped_column(String(256))
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    error_reason: Mapped[str | None] = mapped_column(Text)
    sha256: Mapped[str | None] = mapped_column(String(64))
    file_size_bytes: Mapped[int | None] = mapped_column(Integer)
    page_count: Mapped[int | None] = mapped_column(Integer)


class Group(Base):
    __tablename__ = "groups"

    group_code: Mapped[str] = mapped_column(String(64), primary_key=True)
    faculty: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    faculty_slug: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    education_level: Mapped[str] = mapped_column(Text, nullable=False)
    source_file_id: Mapped[str] = mapped_column(
        ForeignKey("source_files.file_id"), nullable=False
    )
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    lessons_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    deferred_cells_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Lesson(Base):
    __tablename__ = "lessons"

    lesson_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source_file_id: Mapped[str] = mapped_column(
        ForeignKey("source_files.file_id"), nullable=False
    )
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    faculty: Mapped[str] = mapped_column(Text, nullable=False)
    education_level: Mapped[str] = mapped_column(Text, nullable=False)
    group_code: Mapped[str] = mapped_column(
        ForeignKey("groups.group_code"), nullable=False
    )
    day_of_week: Mapped[str] = mapped_column(String(32), nullable=False)
    weekday_index: Mapped[int] = mapped_column(Integer, nullable=False)
    lesson_date: Mapped[date | None] = mapped_column(Date)
    week_parity: Mapped[str] = mapped_column(String(8), nullable=False)
    pair_number: Mapped[int] = mapped_column(Integer, nullable=False)
    start_time: Mapped[str | None] = mapped_column(String(8))
    end_time: Mapped[str | None] = mapped_column(String(8))
    subject: Mapped[str] = mapped_column(Text, nullable=False)
    lesson_type: Mapped[str | None] = mapped_column(String(64))
    teacher: Mapped[str | None] = mapped_column(Text)
    subgroup: Mapped[str | None] = mapped_column(String(64))
    room_raw_code: Mapped[str | None] = mapped_column(String(128))
    room_normalized_code: Mapped[str | None] = mapped_column(String(128))
    room_number: Mapped[str | None] = mapped_column(String(32))
    building_number: Mapped[int | None] = mapped_column(Integer)
    building_label: Mapped[str | None] = mapped_column(String(32))
    building_address: Mapped[str | None] = mapped_column(Text)
    address_status: Mapped[str | None] = mapped_column(String(32))
    building_matched: Mapped[bool | None] = mapped_column(Boolean)
    raw_cell_text: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (
        Index("ix_lessons_group_weekday_parity", "group_code", "weekday_index", "week_parity"),
        Index("ix_lessons_subject", "subject"),
        Index("ix_lessons_teacher", "teacher"),
        Index("ix_lessons_room_norm", "room_normalized_code"),
        Index("ix_lessons_room_number", "room_number"),
    )


class WeekInterval(Base):
    __tablename__ = "week_intervals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    start_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    end_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    parity: Mapped[str] = mapped_column(String(8), nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (UniqueConstraint("start_date", "end_date", name="uq_week_interval"),)


class BellSlot(Base):
    __tablename__ = "bell_slots"

    pair_number: Mapped[int] = mapped_column(Integer, primary_key=True)
    start_time: Mapped[str] = mapped_column(String(8), nullable=False)
    end_time: Mapped[str] = mapped_column(String(8), nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)


class Building(Base):
    __tablename__ = "buildings"

    building_number: Mapped[int] = mapped_column(Integer, primary_key=True)
    label: Mapped[str] = mapped_column(String(32), nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    address_status: Mapped[str] = mapped_column(String(32), nullable=False)
    department_name: Mapped[str | None] = mapped_column(Text)
    raw_building: Mapped[str] = mapped_column(Text, nullable=False)
    raw_address: Mapped[str] = mapped_column(Text, nullable=False)


class DeferredCell(Base):
    __tablename__ = "deferred_cells"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_file_id: Mapped[str | None] = mapped_column(String(128), index=True)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    faculty: Mapped[str] = mapped_column(Text, nullable=False)
    group_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    row_index: Mapped[int] = mapped_column(Integer, nullable=False)
    day_of_week: Mapped[str | None] = mapped_column(String(32))
    lesson_date: Mapped[date | None] = mapped_column(Date)
    pair_number_raw: Mapped[str | None] = mapped_column(String(128))
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    raw_room: Mapped[str | None] = mapped_column(String(128))
    reason: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    details: Mapped[str | None] = mapped_column(Text)


class RejectedFile(Base):
    __tablename__ = "rejected_files"

    file_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    faculty: Mapped[str] = mapped_column(Text, nullable=False)
    group_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    local_filename: Mapped[str | None] = mapped_column(String(256))
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str | None] = mapped_column(String(64))