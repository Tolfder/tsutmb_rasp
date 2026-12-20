from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.schemas import RoomMatchOut, RoomOccupancyLessonOut, RoomOccupancyOut
from backend.app.services.day_builder import _weekday_index
from backend.app.services.parity import parity_for_date
from backend.storage.models import Lesson


def normalize_room_code(code: str) -> str:
    return (
        code.replace(" ", "")
        .replace("–", "-")
        .replace("—", "-")
        .replace("-", "")
        .lower()
    )


def room_occupancy(session: Session, code: str, target: date) -> RoomOccupancyOut:
    normalized = normalize_room_code(code)
    parity = parity_for_date(session, target)
    weekday_index = _weekday_index(target)
    if parity is None or weekday_index == 7:
        return RoomOccupancyOut(input=code, normalized=normalized, matches=[])
    room_number_only = normalized.isdigit()
    stmt = select(Lesson).where(Lesson.weekday_index == weekday_index)
    stmt = stmt.where(Lesson.week_parity.in_([parity, "both"]))
    if room_number_only:
        stmt = stmt.where(Lesson.room_number == normalized)
    else:
        stmt = stmt.where(Lesson.room_normalized_code == normalized)
    stmt = stmt.order_by(Lesson.room_normalized_code, Lesson.pair_number)
    lessons = list(session.execute(stmt).scalars())
    seen: set[tuple[str, int, str]] = set()
    grouped: dict[str, list[Lesson]] = {}
    for lesson in lessons:
        key = (lesson.group_code, lesson.pair_number, lesson.subject)
        if key in seen:
            continue
        seen.add(key)
        room_key = lesson.room_normalized_code or ""
        grouped.setdefault(room_key, []).append(lesson)
    matches: list[RoomMatchOut] = []
    for room_code, room_lessons in grouped.items():
        first = room_lessons[0]
        matches.append(
            RoomMatchOut(
                room_normalized_code=room_code,
                building_number=first.building_number,
                building_label=first.building_label,
                building_address=first.building_address,
                address_status=first.address_status,
                lessons=[
                    RoomOccupancyLessonOut(
                        group_code=lesson.group_code,
                        pair_number=lesson.pair_number,
                        start_time=lesson.start_time,
                        end_time=lesson.end_time,
                        subject=lesson.subject,
                    )
                    for lesson in room_lessons
                ],
            )
        )
    return RoomOccupancyOut(input=code, normalized=normalized, matches=matches)