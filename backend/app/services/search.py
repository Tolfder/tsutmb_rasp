from typing import Literal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.app.schemas import SearchItemOut, SearchOut
from backend.storage.models import Lesson

Field = Literal["subject", "teacher", "room"]


def search_lessons(session: Session, field: Field, q: str) -> SearchOut:
    query = q.strip()
    if not query:
        return SearchOut(field=field, query=q, results=[])
    pattern = f"%{query}%"
    stmt = select(Lesson)
    if field == "subject":
        stmt = stmt.where(Lesson.subject.ilike(pattern))
    elif field == "teacher":
        stmt = stmt.where(Lesson.teacher.ilike(pattern))
    else:
        stmt = stmt.where(
            or_(
                Lesson.room_raw_code.ilike(pattern),
                Lesson.room_normalized_code.ilike(pattern),
            )
        )
    stmt = stmt.order_by(Lesson.group_code, Lesson.weekday_index, Lesson.pair_number)
    seen: set[tuple[str, int, int, str, str | None, str | None, str | None]] = set()
    results: list[SearchItemOut] = []
    for lesson in session.execute(stmt).scalars():
        key = (
            lesson.group_code,
            lesson.weekday_index,
            lesson.pair_number,
            lesson.subject,
            lesson.teacher,
            lesson.subgroup,
            lesson.room_raw_code,
        )
        if key in seen:
            continue
        seen.add(key)
        results.append(
            SearchItemOut(
                group_code=lesson.group_code,
                day_of_week=lesson.day_of_week,
                weekday_index=lesson.weekday_index,
                week_parity=lesson.week_parity,
                pair_number=lesson.pair_number,
                start_time=lesson.start_time,
                end_time=lesson.end_time,
                subject=lesson.subject,
                teacher=lesson.teacher,
                room_raw_code=lesson.room_raw_code,
            )
        )
    return SearchOut(field=field, query=q, results=results)