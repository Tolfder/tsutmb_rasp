from datetime import date, datetime, timezone
from pathlib import Path
from typing import cast

import pytest

from backend.parser import pdf_parser
from backend.parser.models import BellSlot, DeferredCellRecord, LessonRecord, SourceFileMeta
from backend.parser.pdf_backend import (
    PdfDocumentProtocol,
    PdfPageProtocol,
    PdfTableFinderProtocol,
    PdfTableProtocol,
)

BBox = tuple[float, float, float, float]
FakeRow = tuple[list[str | None], list[BBox | None]]

DAY_BBOX: BBox = (10.0, 0.0, 50.0, 10.0)
SLOT_BBOX: BBox = (50.0, 0.0, 90.0, 10.0)
WIDE_CONTENT_BBOX: BBox = (90.0, 0.0, 520.0, 10.0)
WIDE_ROOM_BBOX: BBox = (520.0, 0.0, 560.0, 10.0)


class _FakeTableRow:
    def __init__(self, cells: list[BBox | None]) -> None:
        self.cells = cells


class _FakeTable:
    def __init__(self, rows: list[FakeRow]) -> None:
        self._values = [values for values, _ in rows]
        self.rows = [_FakeTableRow(bboxes) for _, bboxes in rows]

    def extract(self) -> list[list[str | None]]:
        return self._values


class _FakeFinder:
    def __init__(self, rows: list[FakeRow]) -> None:
        self.tables = [cast(PdfTableProtocol, _FakeTable(rows))]


class _FakePage:
    def __init__(self, rows: list[FakeRow]) -> None:
        self._finder = _FakeFinder(rows)

    def get_text(self, option: str = 'text') -> str:
        return ''

    def find_tables(self) -> PdfTableFinderProtocol:
        return cast(PdfTableFinderProtocol, self._finder)

    def insert_text(self, point: tuple[float, float], text: str) -> int:
        return 0


class _FakeDocument:
    def __init__(self, pages: list[list[FakeRow]]) -> None:
        self._pages = [_FakePage(rows) for rows in pages]

    def __len__(self) -> int:
        return len(self._pages)

    def load_page(self, page_id: int) -> PdfPageProtocol:
        return cast(PdfPageProtocol, self._pages[page_id])

    def new_page(self) -> PdfPageProtocol:
        raise NotImplementedError

    def tobytes(self) -> bytes:
        return b''

    def close(self) -> None:
        return None


def _row(
    day: str | None,
    slot: str | None,
    content: str,
    room: str | None = None,
) -> FakeRow:
    values: list[str | None] = [day, slot, content, None, None, room]
    bboxes: list[BBox | None] = [
        DAY_BBOX if day is not None else None,
        SLOT_BBOX if slot is not None else None,
        WIDE_CONTENT_BBOX,
        None,
        None,
        WIDE_ROOM_BBOX if room is not None else None,
    ]
    return values, bboxes


def _bells() -> list[BellSlot]:
    times = [
        (1, '09:00', '10:30'),
        (2, '10:40', '12:10'),
        (3, '12:30', '14:00'),
        (4, '14:10', '15:40'),
        (5, '15:50', '17:20'),
        (6, '17:30', '19:00'),
        (7, '19:10', '20:40'),
    ]
    return [
        BellSlot(pair_number=number, start_time=start, end_time=end, raw_text=f'{number} пара')
        for number, start, end in times
    ]


def _meta() -> SourceFileMeta:
    return SourceFileMeta(
        file_id='fite_0401_1003',
        faculty='ФИТиЭ',
        faculty_slug='fite',
        education_level='БАКАЛАВРИАТ',
        group_code='0401/1003',
        source_url='https://example.test/0401-1003.pdf',
        local_filename='0401-1003.pdf',
        collected_at=datetime(2026, 12, 17, 10, 0, tzinfo=timezone.utc),
        status='ok',
    )


def _parse_pages(
    monkeypatch: pytest.MonkeyPatch,
    pages: list[list[FakeRow]],
) -> tuple[list[LessonRecord], list[DeferredCellRecord]]:
    document = _FakeDocument(pages)

    def fake_open(_path: Path) -> PdfDocumentProtocol:
        return cast(PdfDocumentProtocol, document)

    monkeypatch.setattr(pdf_parser, 'open_pdf', fake_open)
    return pdf_parser.parse_schedule_pdf(
        pdf_path=Path('fake.pdf'),
        source_meta=_meta(),
        bell_slots=_bells(),
        buildings_by_number={},
        week_intervals=[],
    )


def test_page_break_headerless_day_and_repeated_header(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    page_one = [
        _row('Вторник 10.11.2026 / 17.11.2026', '7 пара\n19:10 : 20:40', ''),
        _row(None, '1 пара\n09:00 : 10:30', 'Физика (Лекции)\nИванов И. И.'),
        _row(None, None, 'Химия (Лекции)\nПетров П. П.'),
        _row(None, '2 пара\n10:40 : 12:10', 'Математика (Практ. раб.)\nСидоров С. С.'),
        _row(None, None, 'Информатика (Лаб. раб.)\nКузнецов К. К.'),
        _row(None, '3 пара\n12:30 : 14:00', 'История (Практ. раб.)\nСмирнов С. С.'),
    ]
    page_two = [
        _row(
            'Среда 11.11.2026 / 18.11.2026',
            '12:30 : 14:00',
            'Программирование на Python (Лекции)\nДоцент, к.н., Скворцов А. А.',
            '409 - К4',
        ),
        _row(
            None,
            '4 пара\n14:10 : 15:40',
            'Базы данных (Лекции)\nДоцент, к.н., Лопатин Д. В.',
        ),
        _row(None, None, 'Базы данных (Практ. раб.)\nДоцент, к.н., Лопатин Д. В.'),
    ]

    lessons, deferred = _parse_pages(monkeypatch, [page_one, page_two])

    assert deferred == []
    assert len(lessons) == 8
    assert all(lesson.day_of_week == 'Среда' for lesson in lessons)
    assert all(lesson.weekday_index == 3 for lesson in lessons)
    assert {(lesson.lesson_date, lesson.week_parity) for lesson in lessons} == {
        (date(2026, 11, 11), 'odd'),
        (date(2026, 11, 18), 'even'),
    }
    by_pair = {(lesson.lesson_date, lesson.pair_number): lesson.subject for lesson in lessons}
    assert by_pair[(date(2026, 11, 11), 1)] == 'Физика'
    assert by_pair[(date(2026, 11, 18), 1)] == 'Химия'
    assert by_pair[(date(2026, 11, 11), 2)] == 'Математика'
    assert by_pair[(date(2026, 11, 18), 2)] == 'Информатика'
    assert by_pair[(date(2026, 11, 11), 3)] == 'История'
    assert by_pair[(date(2026, 11, 18), 3)] == 'Программирование на Python'
    assert by_pair[(date(2026, 11, 11), 4)] == 'Базы данных'
    assert by_pair[(date(2026, 11, 18), 4)] == 'Базы данных'


def test_headerless_day_without_repeated_header(monkeypatch: pytest.MonkeyPatch) -> None:
    page_one = [
        _row('Вторник 10.11.2026 / 17.11.2026', '7 пара\n19:10 : 20:40', ''),
        _row(None, '1 пара\n09:00 : 10:30', 'Физика (Лекции)\nИванов И. И.'),
        _row(None, None, 'Химия (Лекции)\nПетров П. П.'),
    ]
    page_two = [
        _row(
            'Четверг 12.11.2026 / 19.11.2026',
            '1 пара\n09:00 : 10:30',
            'Биология (Лекции)\nКозлов К. К.',
        ),
    ]

    lessons, deferred = _parse_pages(monkeypatch, [page_one, page_two])

    assert deferred == []
    assert len(lessons) == 3
    wednesday = [lesson for lesson in lessons if lesson.day_of_week == 'Среда']
    thursday = [lesson for lesson in lessons if lesson.day_of_week == 'Четверг']
    assert len(wednesday) == 2
    assert {lesson.lesson_date for lesson in wednesday} == {
        date(2026, 11, 11),
        date(2026, 11, 18),
    }
    assert len(thursday) == 1
    assert thursday[0].lesson_date == date(2026, 11, 12)
    assert thursday[0].weekday_index == 4


def test_page_split_lesson_teacher_row_relocates_fragment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    page_one = [
        _row('Вторник 10.11.2026 / 17.11.2026', '7 пара\n19:10 : 20:40', ''),
        _row(None, '1 пара\n09:00 : 10:30', 'Иностранный язык (Лаб. раб.)*'),
        _row(None, None, 'Иностранный язык (Лаб. раб.)*'),
        _row(
            None,
            None,
            'Основы информационной безопасности (Лекции)',
            '413 К4',
        ),
    ]
    page_two = [
        _row(
            'Среда 11.11.2026 / 18.11.2026',
            '2 пара\n10:40 : 12:10',
            'Доцент, к.н., Михайлова Е. М.',
        ),
        _row(
            None,
            None,
            'Основы информационной безопасности (Практ. раб.)\n'
            'Доцент, к.н., Михайлова Е. М.',
            '413 - К4',
        ),
    ]

    lessons, deferred = _parse_pages(monkeypatch, [page_one, page_two])

    assert deferred == []
    assert all(lesson.day_of_week == 'Среда' for lesson in lessons)
    by_pair = {
        (lesson.lesson_date, lesson.pair_number, lesson.week_parity): lesson
        for lesson in lessons
    }
    lecture = by_pair[(date(2026, 11, 11), 2, 'odd')]
    assert lecture.subject == 'Основы информационной безопасности'
    assert lecture.lesson_type == 'Лекции'
    assert lecture.teacher == 'Доцент, к.н., Михайлова Е. М.'
    assert lecture.start_time == '10:40'
    assert lecture.end_time == '12:10'
    practice = by_pair[(date(2026, 11, 18), 2, 'even')]
    assert practice.subject == 'Основы информационной безопасности'
    assert practice.lesson_type == 'Практ. раб.'
    assert len(lessons) == 4


def test_teacher_row_without_slot_completes_previous_fragment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    page_one = [
        _row('Вторник 10.11.2026 / 17.11.2026', '7 пара\n19:10 : 20:40', ''),
        _row(None, '1 пара\n09:00 : 10:30', 'Физика (Лекции)'),
        _row(None, None, 'Физика (Лекции)', '411 К2'),
    ]
    page_two = [
        _row('Среда 11.11.2026 / 18.11.2026', None, 'Доцент, к.н., Иванов И. И.'),
    ]

    lessons, deferred = _parse_pages(monkeypatch, [page_one, page_two])

    assert deferred == []
    assert len(lessons) == 2
    assert lessons[1].lesson_date == date(2026, 11, 18)
    assert lessons[1].pair_number == 1
    assert lessons[1].teacher == 'Доцент, к.н., Иванов И. И.'


def test_next_day_after_saturday_skips_to_next_week() -> None:
    saturday = pdf_parser.parse_day_header('Суббота 05.09.2026 / 12.09.2026')
    assert saturday is not None

    monday = pdf_parser._next_day_context(saturday)

    assert monday.day_of_week == 'Понедельник'
    assert monday.weekday_index == 1
    assert monday.odd_date == date(2026, 9, 14)
    assert monday.even_date == date(2026, 9, 21)
