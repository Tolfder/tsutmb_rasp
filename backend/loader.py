import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.storage.db import Base, SessionLocal, engine
from backend.storage.models import (
    BellSlot,
    Building,
    DeferredCell,
    Group,
    Lesson,
    RejectedFile,
    SourceFile,
    WeekInterval,
)


def _read_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def _to_date(value: object) -> date | None:
    if value is None:
        return None
    return date.fromisoformat(str(value))


def _to_datetime(value: object) -> datetime:
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


BATCH_SIZE = 500


def _upsert(
    session: Session,
    model: type[Base],
    rows: list[dict[str, Any]],
    keys: list[str],
) -> None:
    if not rows:
        return
    for start in range(0, len(rows), BATCH_SIZE):
        chunk = rows[start : start + BATCH_SIZE]
        stmt = insert(model).values(chunk)
        update_cols = {
            c.name: getattr(stmt.excluded, c.name)
            for c in model.__table__.columns
            if c.name not in keys
        }
        stmt = stmt.on_conflict_do_update(index_elements=keys, set_=update_cols)
        session.execute(stmt)
        session.commit()


def load_source_files(session: Session, data_dir: Path) -> None:
    raw = _read_json(data_dir / "source_files.json")
    rows: list[dict[str, Any]] = []
    for item in raw:
        rows.append(
            {
                "file_id": item["file_id"],
                "faculty": item["faculty"],
                "faculty_slug": item["faculty_slug"],
                "education_level": item["education_level"],
                "group_code": item["group_code"],
                "source_url": item["source_url"],
                "local_filename": item.get("local_filename"),
                "collected_at": _to_datetime(item["collected_at"]),
                "status": item["status"],
                "error_reason": item.get("error_reason"),
                "sha256": item.get("sha256"),
                "file_size_bytes": item.get("file_size_bytes"),
                "page_count": item.get("page_count"),
            }
        )
    _upsert(session, SourceFile, rows, ["file_id"])


def load_groups(session: Session, data_dir: Path) -> None:
    raw = _read_json(data_dir / "groups.json")
    rows: list[dict[str, Any]] = []
    for item in raw:
        rows.append(
            {
                "group_code": item["group_code"],
                "faculty": item["faculty"],
                "faculty_slug": item["faculty_slug"],
                "education_level": item["education_level"],
                "source_file_id": item["source_file_id"],
                "source_url": item["source_url"],
                "lessons_count": item["lessons_count"],
                "deferred_cells_count": item["deferred_cells_count"],
            }
        )
    _upsert(session, Group, rows, ["group_code"])


def load_lessons(session: Session, data_dir: Path) -> None:
    raw = _read_json(data_dir / "lessons.json")
    rows: list[dict[str, Any]] = []
    for item in raw:
        room = item.get("room") or {}
        rows.append(
            {
                "lesson_id": item["lesson_id"],
                "source_file_id": item["source_file_id"],
                "source_url": item["source_url"],
                "faculty": item["faculty"],
                "education_level": item["education_level"],
                "group_code": item["group_code"],
                "day_of_week": item["day_of_week"],
                "weekday_index": item["weekday_index"],
                "lesson_date": _to_date(item.get("lesson_date")),
                "week_parity": item["week_parity"],
                "pair_number": item["pair_number"],
                "start_time": item.get("start_time"),
                "end_time": item.get("end_time"),
                "subject": item["subject"],
                "lesson_type": item.get("lesson_type"),
                "teacher": item.get("teacher"),
                "subgroup": item.get("subgroup"),
                "room_raw_code": room.get("raw_code"),
                "room_normalized_code": room.get("normalized_code"),
                "room_number": room.get("room_number"),
                "building_number": room.get("building_number"),
                "building_label": room.get("building_label"),
                "building_address": room.get("building_address"),
                "address_status": room.get("address_status"),
                "building_matched": room.get("building_matched"),
                "raw_cell_text": item["raw_cell_text"],
            }
        )
    _upsert(session, Lesson, rows, ["lesson_id"])


def load_week_intervals(session: Session, data_dir: Path) -> None:
    raw = _read_json(data_dir / "week_grid.json")
    rows: list[dict[str, Any]] = []
    for item in raw["intervals"]:
        rows.append(
            {
                "start_date": _to_date(item["start_date"]),
                "end_date": _to_date(item["end_date"]),
                "parity": item["parity"],
                "raw_text": item["raw_text"],
                "source_url": item["source_url"],
            }
        )
    if not rows:
        return
    existing = {
        (r.start_date, r.end_date)
        for r in session.execute(select(WeekInterval)).scalars()
    }
    for row in rows:
        key = (row["start_date"], row["end_date"])
        if key in existing:
            session.execute(
                update(WeekInterval)
                .where(WeekInterval.start_date == row["start_date"])
                .where(WeekInterval.end_date == row["end_date"])
                .values(
                    parity=row["parity"],
                    raw_text=row["raw_text"],
                    source_url=row["source_url"],
                )
            )
        else:
            session.add(WeekInterval(**row))


def load_bell_slots(session: Session, data_dir: Path) -> None:
    raw = _read_json(data_dir / "bell_schedule.json")
    rows: list[dict[str, Any]] = []
    for item in raw["slots"]:
        rows.append(
            {
                "pair_number": item["pair_number"],
                "start_time": item["start_time"],
                "end_time": item["end_time"],
                "raw_text": item["raw_text"],
            }
        )
    _upsert(session, BellSlot, rows, ["pair_number"])


def load_buildings(session: Session, data_dir: Path) -> None:
    raw = _read_json(data_dir / "buildings.json")
    rows: list[dict[str, Any]] = []
    for item in raw["buildings"]:
        rows.append(
            {
                "building_number": item["building_number"],
                "label": item["label"],
                "address": item["address"],
                "address_status": item["address_status"],
                "department_name": item.get("department_name"),
                "raw_building": item["raw_building"],
                "raw_address": item["raw_address"],
            }
        )
    _upsert(session, Building, rows, ["building_number"])


def load_deferred(session: Session, data_dir: Path) -> None:
    raw = _read_json(data_dir / "qa_report.json")
    session.execute(delete(DeferredCell))
    for item in raw["deferred_cells"]:
        session.add(
            DeferredCell(
                source_file_id=item.get("source_file_id"),
                source_url=item["source_url"],
                faculty=item["faculty"],
                group_code=item["group_code"],
                page_number=item["page_number"],
                row_index=item["row_index"],
                day_of_week=item.get("day_of_week"),
                lesson_date=_to_date(item.get("lesson_date")),
                pair_number_raw=item.get("pair_number_raw"),
                raw_text=item["raw_text"],
                raw_room=item.get("raw_room"),
                reason=item["reason"],
                details=item.get("details"),
            )
        )


def load_rejected(session: Session, data_dir: Path) -> None:
    raw = _read_json(data_dir / "rejected_files.json")
    session.execute(delete(RejectedFile))
    for item in raw:
        session.add(
            RejectedFile(
                file_id=item["file_id"],
                faculty=item["faculty"],
                group_code=item["group_code"],
                source_url=item["source_url"],
                local_filename=item.get("local_filename"),
                collected_at=_to_datetime(item["collected_at"]),
                status=item["status"],
                reason=item["reason"],
                sha256=item.get("sha256"),
            )
        )


def run_loader(data_dir: Path | None = None) -> None:
    settings = get_settings()
    target = data_dir or Path(settings.data_dir) / "processed"
    Base.metadata.create_all(engine)
    with SessionLocal() as session:
        load_source_files(session, target)
        load_groups(session, target)
        load_lessons(session, target)
        load_week_intervals(session, target)
        load_bell_slots(session, target)
        load_buildings(session, target)
        load_deferred(session, target)
        load_rejected(session, target)
        session.commit()


if __name__ == "__main__":
    run_loader()