from typing import Literal

from pydantic import BaseModel


class RoomOut(BaseModel):
    raw_code: str | None
    normalized_code: str | None
    room_number: str | None
    building_number: int | None
    building_label: str | None
    building_address: str | None
    address_status: str | None
    building_matched: bool | None


class LessonOut(BaseModel):
    lesson_id: str
    day_of_week: str
    weekday_index: int
    week_parity: str
    pair_number: int
    start_time: str | None
    end_time: str | None
    subject: str
    lesson_type: str | None
    teacher: str | None
    subgroup: str | None
    room: RoomOut | None


class DayOut(BaseModel):
    date: str
    weekday_index: int
    day_of_week: str
    parity: Literal["odd", "even"] | None
    parity_label: str
    lessons: list[LessonOut]
    note: str | None


class DayViewOut(BaseModel):
    group_code: str
    faculty: str
    source_url: str
    selected_date: str
    parity: Literal["odd", "even"] | None
    parity_label: str
    today: DayOut
    tomorrow: DayOut
    week: list[DayOut]


class GroupListItemOut(BaseModel):
    group_code: str
    faculty: str
    faculty_slug: str
    education_level: str
    source_url: str
    lessons_count: int
    deferred_cells_count: int


class GroupCellHalfOut(BaseModel):
    subject: str
    lesson_type: str | None
    teacher: str | None
    subgroup: str | None
    room: RoomOut | None


class GroupCellOut(BaseModel):
    weekday_index: int
    day_of_week: str
    pair_number: int
    odd: GroupCellHalfOut | None
    even: GroupCellHalfOut | None
    both: GroupCellHalfOut | None


class GroupViewOut(BaseModel):
    group_code: str
    faculty: str
    source_url: str
    cells: list[GroupCellOut]


class SearchItemOut(BaseModel):
    group_code: str
    day_of_week: str
    weekday_index: int
    week_parity: str
    pair_number: int
    start_time: str | None
    end_time: str | None
    subject: str
    teacher: str | None
    room_raw_code: str | None


class SearchOut(BaseModel):
    field: Literal["subject", "teacher", "room"]
    query: str
    results: list[SearchItemOut]


class RoomOccupancyLessonOut(BaseModel):
    group_code: str
    pair_number: int
    start_time: str | None
    end_time: str | None
    subject: str


class RoomMatchOut(BaseModel):
    room_normalized_code: str
    building_number: int | None
    building_label: str | None
    building_address: str | None
    address_status: str | None
    lessons: list[RoomOccupancyLessonOut]


class RoomOccupancyOut(BaseModel):
    input: str
    normalized: str
    matches: list[RoomMatchOut]


class CalendarDayOut(BaseModel):
    date: str
    weekday_index: int
    parity: Literal["odd", "even"] | None
    parity_label: str


class DeferredCellOut(BaseModel):
    source_file_id: str | None
    source_url: str
    faculty: str
    group_code: str
    page_number: int
    row_index: int
    day_of_week: str | None
    pair_number_raw: str | None
    raw_text: str
    raw_room: str | None
    reason: str
    details: str | None


class RejectedFileOut(BaseModel):
    file_id: str
    faculty: str
    group_code: str
    source_url: str
    status: str
    reason: str


class QAReportOut(BaseModel):
    rejected_files_count: int
    deferred_cells_count: int
    deferred_by_reason: dict[str, int]
    deferred_cells: list[DeferredCellOut]
    rejected_files: list[RejectedFileOut]