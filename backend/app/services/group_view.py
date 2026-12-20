from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.schemas import GroupCellHalfOut, GroupCellOut, GroupViewOut, RoomOut
from backend.storage.models import Group, Lesson


def _room_out(lesson: Lesson) -> RoomOut | None:
    if lesson.room_normalized_code is None and lesson.room_raw_code is None:
        return None
    return RoomOut(
        raw_code=lesson.room_raw_code,
        normalized_code=lesson.room_normalized_code,
        room_number=lesson.room_number,
        building_number=lesson.building_number,
        building_label=lesson.building_label,
        building_address=lesson.building_address,
        address_status=lesson.address_status,
        building_matched=lesson.building_matched,
    )


def _half(lesson: Lesson) -> GroupCellHalfOut:
    return GroupCellHalfOut(
        subject=lesson.subject,
        lesson_type=lesson.lesson_type,
        teacher=lesson.teacher,
        subgroup=lesson.subgroup,
        room=_room_out(lesson),
    )


def build_group_view(session: Session, group: Group) -> GroupViewOut:
    stmt = (
        select(Lesson)
        .where(Lesson.group_code == group.group_code)
        .order_by(Lesson.weekday_index, Lesson.pair_number, Lesson.subgroup)
    )
    lessons = list(session.execute(stmt).scalars())
    cells: dict[tuple[int, int], GroupCellOut] = {}
    for lesson in lessons:
        key = (lesson.weekday_index, lesson.pair_number)
        cell = cells.get(key)
        if cell is None:
            cell = GroupCellOut(
                weekday_index=lesson.weekday_index,
                day_of_week=lesson.day_of_week,
                pair_number=lesson.pair_number,
                odd=None,
                even=None,
                both=None,
            )
            cells[key] = cell
        half = _half(lesson)
        if lesson.week_parity == "odd":
            cell.odd = half
        elif lesson.week_parity == "even":
            cell.even = half
        else:
            cell.both = half
    ordered = [cells[key] for key in sorted(cells)]
    return GroupViewOut(
        group_code=group.group_code,
        faculty=group.faculty,
        source_url=group.source_url,
        cells=ordered,
    )