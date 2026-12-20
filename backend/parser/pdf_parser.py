import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from backend.parser.cell_parser import (
    LESSON_TYPE_PATTERN,
    TEACHER_PREFIX_PATTERN,
    parse_cell_content,
)
from backend.parser.models import (
    BellSlot,
    BuildingRecord,
    DeferredCellRecord,
    LessonRecord,
    SourceFileMeta,
    WeekInterval,
    WeekParity,
)
from backend.parser.pdf_backend import PdfTableRowProtocol, open_pdf
from backend.parser.references import lookup_bell_slot
from backend.parser.rooms import clean_room_raw_text, resolve_room_info
from backend.parser.weeks import resolve_week_parity

WEEKDAYS: tuple[tuple[str, int], ...] = (
    ('Понедельник', 1),
    ('Вторник', 2),
    ('Среда', 3),
    ('Четверг', 4),
    ('Пятница', 5),
    ('Суббота', 6),
    ('Воскресенье', 7),
)

WEEKDAY_STEMS: tuple[tuple[str, str, int], ...] = (
    ('понед', 'Понедельник', 1),
    ('вторн', 'Вторник', 2),
    ('сред', 'Среда', 3),
    ('четв', 'Четверг', 4),
    ('пятн', 'Пятница', 5),
    ('субб', 'Суббота', 6),
    ('воскр', 'Воскресенье', 7),
)

FULL_DATE_PATTERN = re.compile(r'\b(\d{2}\.\d{2}\.\d{4})\b')
SLOT_NUMBER_PATTERN = re.compile(r'(\d+)\s*(пара|урок)', re.IGNORECASE)
SLOT_TIME_PATTERN = re.compile(r'(\d{1,2})[.:](\d{2})\s*[-:]\s*(\d{1,2})[.:](\d{2})')
APPENDIX_LINE_PATTERN = re.compile(r'\([^)]+\)\s*[-–—]')


@dataclass(frozen=True)
class DayContext:
    day_of_week: str
    weekday_index: int
    odd_date: date | None
    even_date: date | None
    is_single_date: bool


@dataclass(frozen=True)
class SlotContext:
    pair_number: int | None
    slot_kind: str
    printed_start: str | None
    printed_end: str | None
    raw_slot: str


@dataclass(frozen=True)
class RowSegment:
    content: str
    room: str | None
    subgroup_label: str | None


def _parse_date_str(value: str) -> date | None:
    try:
        return datetime.strptime(value, '%d.%m.%Y').date()
    except ValueError:
        return None


def parse_day_header(raw_cell: str) -> DayContext | None:
    cleaned = ' '.join(raw_cell.split())
    if not cleaned:
        return None
    lowered = cleaned.lower()
    day_name: str | None = None
    weekday_index = 0
    for stem, canonical, idx in WEEKDAY_STEMS:
        if stem in lowered:
            day_name = canonical
            weekday_index = idx
            break
    if day_name is None:
        return None

    if '/' in cleaned:
        left_raw, right_raw = cleaned.split('/', 1)
        left_match = FULL_DATE_PATTERN.search(left_raw)
        right_match = FULL_DATE_PATTERN.search(right_raw)
        odd_date = _parse_date_str(left_match.group(1)) if left_match else None
        even_date = _parse_date_str(right_match.group(1)) if right_match else None
        right_trimmed = right_raw.strip()
        left_trimmed = left_raw.strip()
        if odd_date is not None and even_date is None and right_trimmed not in ('', '-', '–', '—'):
            candidate = odd_date + timedelta(days=7)
            candidate_str = candidate.strftime('%d.%m.%Y')
            digits_fragment = re.sub(r'[^0-9.]', '', right_trimmed)
            if digits_fragment and (
                candidate_str.startswith(digits_fragment) or candidate_str.endswith(digits_fragment)
            ):
                even_date = candidate
        if even_date is not None and odd_date is None and left_trimmed not in ('', '-', '–', '—'):
            candidate = even_date - timedelta(days=7)
            candidate_str = candidate.strftime('%d.%m.%Y')
            digits_fragment = re.sub(r'[^0-9.]', '', left_trimmed)
            if digits_fragment and (
                candidate_str.startswith(digits_fragment) or candidate_str.endswith(digits_fragment)
            ):
                odd_date = candidate
        return DayContext(
            day_of_week=day_name,
            weekday_index=weekday_index,
            odd_date=odd_date,
            even_date=even_date,
            is_single_date=False,
        )

    dates = FULL_DATE_PATTERN.findall(cleaned)
    if len(dates) == 1:
        single_dt = _parse_date_str(dates[0])
        return DayContext(
            day_of_week=day_name,
            weekday_index=weekday_index,
            odd_date=single_dt,
            even_date=None,
            is_single_date=True,
        )
    return DayContext(
        day_of_week=day_name,
        weekday_index=weekday_index,
        odd_date=None,
        even_date=None,
        is_single_date=False,
    )


def parse_slot_header(raw_cell: str, bell_slots: list[BellSlot]) -> SlotContext | None:
    cleaned = ' '.join(raw_cell.split())
    if not cleaned:
        return None
    time_match = SLOT_TIME_PATTERN.search(cleaned)
    printed_start: str | None = None
    printed_end: str | None = None
    if time_match:
        printed_start = f'{int(time_match.group(1)):02d}:{int(time_match.group(2)):02d}'
        printed_end = f'{int(time_match.group(3)):02d}:{int(time_match.group(4)):02d}'

    num_match = SLOT_NUMBER_PATTERN.search(cleaned)
    if num_match:
        return SlotContext(
            pair_number=int(num_match.group(1)),
            slot_kind=num_match.group(2).lower(),
            printed_start=printed_start,
            printed_end=printed_end,
            raw_slot=cleaned,
        )

    if printed_start and printed_end:
        for slot in bell_slots:
            if slot.start_time == printed_start and slot.end_time == printed_end:
                return SlotContext(
                    pair_number=slot.pair_number,
                    slot_kind='пара',
                    printed_start=printed_start,
                    printed_end=printed_end,
                    raw_slot=cleaned,
                )
        return SlotContext(
            pair_number=None,
            slot_kind='урок',
            printed_start=printed_start,
            printed_end=printed_end,
            raw_slot=cleaned,
        )
    return None


def _is_banner_or_header_row(row: list[str | None]) -> bool:
    non_empty = [' '.join(cell.split()) for cell in row if cell and cell.strip()]
    if not non_empty:
        return False
    joined = ' '.join(non_empty).lower()
    if 'утверждаю' in joined or 'расписание занятий' in joined or 'согласовано' in joined:
        return True
    if 'дни недели' in joined and 'часы' in joined:
        return True
    if (
        len(row) >= 4
        and (row[1] or '').strip().lower() in ('пара', 'урок')
        and any('ауд' in cell.lower() for cell in non_empty)
    ):
        return True
    return False


def _extract_row_segments(
    row: list[str | None],
    cell_bboxes: list[tuple[float, float, float, float] | None],
    content_x0: float,
    table_x1: float,
) -> list[RowSegment]:
    if len(row) <= 2:
        return []
    zone_width = max(table_x1 - content_x0, 1.0)
    midpoint = content_x0 + zone_width / 2.0

    visible: list[tuple[int, str, tuple[float, float, float, float] | None]] = []
    for col_idx in range(2, len(row)):
        val = row[col_idx]
        bbox = cell_bboxes[col_idx] if col_idx < len(cell_bboxes) else None
        if val is None and bbox is None:
            continue
        visible.append((col_idx, (val or '').strip(), bbox))

    if not visible:
        return []

    has_bboxes = all(bbox is not None for _, _, bbox in visible)
    if not has_bboxes:
        segments_no_bbox: list[RowSegment] = []
        idx = 0
        while idx < len(visible):
            _, content_text, _ = visible[idx]
            room_text: str | None = None
            if idx + 1 < len(visible):
                room_text = visible[idx + 1][1] or None
                idx += 2
            else:
                idx += 1
            segments_no_bbox.append(
                RowSegment(content=content_text, room=room_text, subgroup_label=None)
            )
        return segments_no_bbox

    segments: list[RowSegment] = []
    idx = 0
    while idx < len(visible):
        _, text, bbox = visible[idx]
        assert bbox is not None
        width = bbox[2] - bbox[0]
        if width <= 80.0 and idx > 0:
            idx += 1
            continue
        seg_room: str | None = None
        if idx + 1 < len(visible):
            next_bbox = visible[idx + 1][2]
            assert next_bbox is not None
            next_width = next_bbox[2] - next_bbox[0]
            if next_width <= 80.0:
                seg_room = visible[idx + 1][1] or None
                idx += 2
            else:
                idx += 1
        else:
            idx += 1
        subgroup_label: str | None = None
        width_ratio = width / zone_width
        if width_ratio < 0.55:
            center_x = (bbox[0] + bbox[2]) / 2.0
            subgroup_label = '1 подгруппа' if center_x < midpoint else '2 подгруппа'
        segments.append(
            RowSegment(content=text, room=seg_room, subgroup_label=subgroup_label)
        )
    return segments


def _split_multi_entry_appendix(
    content: str,
    room: str | None,
) -> list[tuple[str, str | None]]:
    content_lines = [line.strip() for line in content.splitlines() if line.strip()]
    if len(content_lines) <= 1:
        return [(content, room)]
    if not all(APPENDIX_LINE_PATTERN.search(line) for line in content_lines):
        return [(content, room)]
    room_lines = [line.strip() for line in (room or '').splitlines() if line.strip()]
    result: list[tuple[str, str | None]] = []
    for idx, line in enumerate(content_lines):
        if idx < len(room_lines):
            matched_room: str | None = room_lines[idx]
        elif len(room_lines) == 1:
            matched_room = room
        else:
            matched_room = None
        result.append((line, matched_room))
    return result


def _make_lesson_id(
    file_id: str,
    page_number: int,
    row_index: int,
    seg_index: int,
    sub_index: int,
    parity: WeekParity,
) -> str:
    raw = f'{file_id}:{page_number}:{row_index}:{seg_index}:{sub_index}:{parity}'
    return hashlib.sha1(raw.encode('utf-8')).hexdigest()[:16]


def _resolve_times(
    slot: SlotContext,
    bell_slots: list[BellSlot],
) -> tuple[str | None, str | None]:
    if slot.pair_number is None or not 1 <= slot.pair_number <= 7:
        return None, None
    if slot.slot_kind == 'урок' and slot.printed_start and slot.printed_end:
        return slot.printed_start, slot.printed_end
    bell = lookup_bell_slot(slot.pair_number, bell_slots)
    if bell is not None:
        return bell.start_time, bell.end_time
    return None, None


def _teacher_continuation_text(segments: list[RowSegment]) -> str | None:
    non_empty = [seg for seg in segments if seg.content]
    if len(non_empty) != 1:
        return None
    text = non_empty[0].content
    if LESSON_TYPE_PATTERN.search(text):
        return None
    if not TEACHER_PREFIX_PATTERN.match(text):
        return None
    return text


def _parity_for_single_date(
    target_date: date | None,
    week_intervals: list[WeekInterval],
) -> WeekParity:
    if target_date is None:
        return 'both'
    result = resolve_week_parity(target_date, week_intervals)
    if result.status == 'odd':
        return 'odd'
    if result.status == 'even':
        return 'even'
    return 'both'


WEEKDAY_NAMES = {index: name for name, index in WEEKDAYS}


def _same_day_context(left: DayContext, right: DayContext) -> bool:
    if left.weekday_index != right.weekday_index:
        return False
    if left.odd_date is not None and right.odd_date is not None:
        if left.odd_date != right.odd_date:
            return False
    if left.even_date is not None and right.even_date is not None:
        if left.even_date != right.even_date:
            return False
    return True


def _merge_day_context(left: DayContext, right: DayContext) -> DayContext:
    return DayContext(
        day_of_week=left.day_of_week,
        weekday_index=left.weekday_index,
        odd_date=left.odd_date if left.odd_date is not None else right.odd_date,
        even_date=left.even_date if left.even_date is not None else right.even_date,
        is_single_date=left.is_single_date and right.is_single_date,
    )


def _next_day_context(day: DayContext) -> DayContext:
    if day.weekday_index == 6:
        next_index = 1
        delta = timedelta(days=9)
    elif day.weekday_index == 7:
        next_index = 1
        delta = timedelta(days=1)
    else:
        next_index = day.weekday_index + 1
        delta = timedelta(days=1)
    return DayContext(
        day_of_week=WEEKDAY_NAMES[next_index],
        weekday_index=next_index,
        odd_date=day.odd_date + delta if day.odd_date is not None else None,
        even_date=day.even_date + delta if day.even_date is not None else None,
        is_single_date=day.is_single_date,
    )


def parse_schedule_pdf(
    pdf_path: Path,
    source_meta: SourceFileMeta,
    bell_slots: list[BellSlot],
    buildings_by_number: dict[int, BuildingRecord],
    week_intervals: list[WeekInterval],
) -> tuple[list[LessonRecord], list[DeferredCellRecord]]:
    lessons: list[LessonRecord] = []
    deferred: list[DeferredCellRecord] = []

    document = open_pdf(pdf_path)
    try:
        current_day: DayContext | None = None
        current_slot: SlotContext | None = None
        slot_subrow_index = 0
        pending_timeless_pair: list[tuple[int, int, list[RowSegment]]] = []

        def flush_timeless_slot() -> None:
            nonlocal pending_timeless_pair
            if not pending_timeless_pair or current_day is None or current_slot is None:
                pending_timeless_pair = []
                return
            if len(pending_timeless_pair) == 2:
                top_page, top_row, top_segs = pending_timeless_pair[0]
                bot_page, bot_row, bot_segs = pending_timeless_pair[1]
                same_count = len(top_segs) == len(bot_segs)
                identical = same_count and all(
                    t.content == b.content
                    and clean_room_raw_text(t.room or '') == clean_room_raw_text(b.room or '')
                    and t.subgroup_label == b.subgroup_label
                    for t, b in zip(top_segs, bot_segs, strict=True)
                )
                if identical:
                    _emit_segments(
                        segments=top_segs,
                        page_number=top_page,
                        row_index=top_row,
                        day_ctx=current_day,
                        slot_ctx=current_slot,
                        default_parity='both',
                        lesson_date=None,
                        source_meta=source_meta,
                        bell_slots=bell_slots,
                        buildings_by_number=buildings_by_number,
                        lessons=lessons,
                        deferred=deferred,
                    )
                else:
                    _emit_segments(
                        segments=top_segs,
                        page_number=top_page,
                        row_index=top_row,
                        day_ctx=current_day,
                        slot_ctx=current_slot,
                        default_parity='odd',
                        lesson_date=None,
                        source_meta=source_meta,
                        bell_slots=bell_slots,
                        buildings_by_number=buildings_by_number,
                        lessons=lessons,
                        deferred=deferred,
                    )
                    _emit_segments(
                        segments=bot_segs,
                        page_number=bot_page,
                        row_index=bot_row,
                        day_ctx=current_day,
                        slot_ctx=current_slot,
                        default_parity='even',
                        lesson_date=None,
                        source_meta=source_meta,
                        bell_slots=bell_slots,
                        buildings_by_number=buildings_by_number,
                        lessons=lessons,
                        deferred=deferred,
                    )
            else:
                for sub_idx, (pg, r_idx, segs) in enumerate(pending_timeless_pair):
                    parity: WeekParity = 'odd' if sub_idx == 0 else 'even'
                    _emit_segments(
                        segments=segs,
                        page_number=pg,
                        row_index=r_idx,
                        day_ctx=current_day,
                        slot_ctx=current_slot,
                        default_parity=parity,
                        lesson_date=None,
                        source_meta=source_meta,
                        bell_slots=bell_slots,
                        buildings_by_number=buildings_by_number,
                        lessons=lessons,
                        deferred=deferred,
                    )
            pending_timeless_pair = []

        def apply_day_header(parsed_day: DayContext) -> None:
            nonlocal current_day, current_slot, slot_subrow_index
            if current_day is not None and _same_day_context(current_day, parsed_day):
                current_day = _merge_day_context(current_day, parsed_day)
                return
            flush_timeless_slot()
            current_day = parsed_day
            current_slot = None
            slot_subrow_index = 0

        def infer_next_day() -> None:
            nonlocal current_day, current_slot, slot_subrow_index
            if current_day is None or current_day.is_single_date:
                return
            flush_timeless_slot()
            current_day = _next_day_context(current_day)
            current_slot = None
            slot_subrow_index = 0

        for page_index in range(len(document)):
            page = document.load_page(page_index)
            finder = page.find_tables()
            for table in finder.tables:
                extracted_rows = table.extract()
                if not extracted_rows:
                    continue
                content_x0, table_x1 = _compute_table_x_bounds(table.rows)
                for row_index, row in enumerate(extracted_rows):
                    if not row or _is_banner_or_header_row(row):
                        continue
                    cell_bboxes = (
                        table.rows[row_index].cells if row_index < len(table.rows) else []
                    )
                    segments = _extract_row_segments(row, cell_bboxes, content_x0, table_x1)

                    if row_index <= 2 and lessons:
                        cont_text = _teacher_continuation_text(segments)
                        if cont_text is not None:
                            day_cell_top = row[0] if len(row) > 0 else None
                            parsed_day_top = (
                                parse_day_header(day_cell_top)
                                if day_cell_top and day_cell_top.strip()
                                else None
                            )
                            slot_cell_top = row[1] if len(row) > 1 else None
                            parsed_slot_top = (
                                parse_slot_header(slot_cell_top, bell_slots)
                                if slot_cell_top is not None and slot_cell_top.strip()
                                else None
                            )
                            last_lesson = lessons[-1]
                            if parsed_slot_top is not None:
                                if parsed_day_top is not None:
                                    apply_day_header(parsed_day_top)
                                can_relocate = (
                                    current_day is not None
                                    and last_lesson.teacher is None
                                    and '*' not in last_lesson.raw_cell_text
                                    and not (
                                        current_day.odd_date is None
                                        and current_day.even_date is None
                                    )
                                    and parsed_slot_top.pair_number is not None
                                    and 1 <= parsed_slot_top.pair_number <= 7
                                )
                                if can_relocate and current_day is not None:
                                    if current_day.is_single_date:
                                        lesson_parity: WeekParity = _parity_for_single_date(
                                            current_day.odd_date,
                                            week_intervals,
                                        )
                                        lesson_date = current_day.odd_date
                                    else:
                                        lesson_parity = 'odd'
                                        lesson_date = current_day.odd_date
                                    start_time, end_time = _resolve_times(
                                        parsed_slot_top,
                                        bell_slots,
                                    )
                                    lessons[-1] = last_lesson.model_copy(
                                        update={
                                            'day_of_week': current_day.day_of_week,
                                            'weekday_index': current_day.weekday_index,
                                            'lesson_date': lesson_date,
                                            'week_parity': lesson_parity,
                                            'pair_number': parsed_slot_top.pair_number,
                                            'start_time': start_time,
                                            'end_time': end_time,
                                            'teacher': cont_text,
                                            'raw_cell_text': (
                                                f'{last_lesson.raw_cell_text}\n{cont_text}'
                                            ),
                                        }
                                    )
                                    current_slot = parsed_slot_top
                                    slot_subrow_index = 0
                                    continue
                            else:
                                if last_lesson.teacher is None:
                                    lessons[-1] = last_lesson.model_copy(
                                        update={'teacher': cont_text}
                                    )
                                if parsed_day_top is not None:
                                    apply_day_header(parsed_day_top)
                                continue

                    day_cell = row[0] if len(row) > 0 else None
                    slot_cell = row[1] if len(row) > 1 else None
                    parsed_day: DayContext | None = None
                    if day_cell and day_cell.strip():
                        parsed_day = parse_day_header(day_cell)
                        if parsed_day is not None:
                            apply_day_header(parsed_day)

                    parsed_slot = (
                        parse_slot_header(slot_cell, bell_slots)
                        if slot_cell is not None and slot_cell.strip()
                        else None
                    )
                    if (
                        parsed_slot is not None
                        and parsed_day is None
                        and current_day is not None
                        and current_slot is not None
                        and not current_day.is_single_date
                        and parsed_slot.pair_number is not None
                        and current_slot.pair_number is not None
                        and parsed_slot.pair_number < current_slot.pair_number
                    ):
                        infer_next_day()

                    if slot_cell is not None and slot_cell.strip():
                        if (
                            current_slot is not None
                            and parsed_slot is not None
                            and parsed_slot.pair_number is not None
                            and parsed_slot.pair_number == current_slot.pair_number
                        ):
                            slot_subrow_index += 1
                        else:
                            flush_timeless_slot()
                            current_slot = parsed_slot
                            slot_subrow_index = 0
                    elif slot_cell is None and current_slot is not None:
                        slot_subrow_index += 1
                    elif not any(seg.content for seg in segments):
                        continue

                    if current_day is None:
                        if any(seg.content for seg in segments):
                            _defer_all_segments(
                                segments=segments,
                                source_meta=source_meta,
                                page_number=page_index + 1,
                                row_index=row_index,
                                day_of_week=None,
                                lesson_date=None,
                                pair_number_raw=current_slot.raw_slot if current_slot else None,
                                reason='unknown_day_of_week',
                                details='не определён день недели для строки таблицы',
                                deferred=deferred,
                            )
                        continue

                    if current_slot is None:
                        if any(seg.content for seg in segments):
                            _defer_all_segments(
                                segments=segments,
                                source_meta=source_meta,
                                page_number=page_index + 1,
                                row_index=row_index,
                                day_of_week=current_day.day_of_week,
                                lesson_date=current_day.odd_date,
                                pair_number_raw=(slot_cell or '').strip() or None,
                                reason='unknown_pair_number',
                                details='не определён номер пары для строки таблицы',
                                deferred=deferred,
                            )
                        continue

                    if current_day.is_single_date:
                        parity = _parity_for_single_date(current_day.odd_date, week_intervals)
                        _emit_segments(
                            segments=segments,
                            page_number=page_index + 1,
                            row_index=row_index,
                            day_ctx=current_day,
                            slot_ctx=current_slot,
                            default_parity=parity,
                            lesson_date=current_day.odd_date,
                            source_meta=source_meta,
                            bell_slots=bell_slots,
                            buildings_by_number=buildings_by_number,
                            lessons=lessons,
                            deferred=deferred,
                        )
                    elif current_day.odd_date is None and current_day.even_date is None:
                        pending_timeless_pair.append((page_index + 1, row_index, segments))
                    else:
                        if slot_subrow_index == 0:
                            sub_parity: WeekParity = 'odd'
                            sub_date = current_day.odd_date
                        else:
                            sub_parity = 'even'
                            sub_date = current_day.even_date
                        _emit_segments(
                            segments=segments,
                            page_number=page_index + 1,
                            row_index=row_index,
                            day_ctx=current_day,
                            slot_ctx=current_slot,
                            default_parity=sub_parity,
                            lesson_date=sub_date,
                            source_meta=source_meta,
                            bell_slots=bell_slots,
                            buildings_by_number=buildings_by_number,
                            lessons=lessons,
                            deferred=deferred,
                        )

        flush_timeless_slot()
    finally:
        document.close()

    return lessons, deferred


def _compute_table_x_bounds(
    rows: Sequence[PdfTableRowProtocol],
) -> tuple[float, float]:
    content_x0 = 100.0
    table_x1 = 565.0
    x0_candidates: list[float] = []
    x1_candidates: list[float] = []
    for row in rows:
        cells = row.cells
        if len(cells) > 2 and cells[2] is not None:
            x0_candidates.append(float(cells[2][0]))
        for bbox in reversed(cells):
            if bbox is not None:
                x1_candidates.append(float(bbox[2]))
                break
    if x0_candidates:
        content_x0 = min(x0_candidates)
    if x1_candidates:
        table_x1 = max(x1_candidates)
    return content_x0, table_x1


def _defer_all_segments(
    segments: list[RowSegment],
    source_meta: SourceFileMeta,
    page_number: int,
    row_index: int,
    day_of_week: str | None,
    lesson_date: date | None,
    pair_number_raw: str | None,
    reason: str,
    details: str,
    deferred: list[DeferredCellRecord],
) -> None:
    for seg in segments:
        if not seg.content:
            continue
        deferred.append(
            DeferredCellRecord(
                source_file_id=source_meta.file_id,
                source_url=source_meta.source_url,
                faculty=source_meta.faculty,
                group_code=source_meta.group_code,
                page_number=page_number,
                row_index=row_index,
                day_of_week=day_of_week,
                lesson_date=lesson_date,
                pair_number_raw=pair_number_raw,
                raw_text=seg.content,
                raw_room=seg.room,
                reason=reason,
                details=details,
            )
        )


def _emit_segments(
    segments: list[RowSegment],
    page_number: int,
    row_index: int,
    day_ctx: DayContext,
    slot_ctx: SlotContext,
    default_parity: WeekParity,
    lesson_date: date | None,
    source_meta: SourceFileMeta,
    bell_slots: list[BellSlot],
    buildings_by_number: dict[int, BuildingRecord],
    lessons: list[LessonRecord],
    deferred: list[DeferredCellRecord],
) -> None:
    non_empty_segments = [seg for seg in segments if seg.content]
    if not non_empty_segments:
        return

    if slot_ctx.pair_number is None:
        _defer_all_segments(
            segments=non_empty_segments,
            source_meta=source_meta,
            page_number=page_number,
            row_index=row_index,
            day_of_week=day_ctx.day_of_week,
            lesson_date=lesson_date,
            pair_number_raw=slot_ctx.raw_slot,
            reason='unknown_pair_number',
            details='номер пары не указан и не сопоставлен с расписанием звонков',
            deferred=deferred,
        )
        return

    if not 1 <= slot_ctx.pair_number <= 7:
        _defer_all_segments(
            segments=non_empty_segments,
            source_meta=source_meta,
            page_number=page_number,
            row_index=row_index,
            day_of_week=day_ctx.day_of_week,
            lesson_date=lesson_date,
            pair_number_raw=slot_ctx.raw_slot,
            reason='pair_number_out_of_range',
            details=f'номер пары {slot_ctx.pair_number} вне диапазона 1-7',
            deferred=deferred,
        )
        return

    start_time, end_time = _resolve_times(slot_ctx, bell_slots)

    for seg_idx, seg in enumerate(non_empty_segments):
        sub_pairs = _split_multi_entry_appendix(seg.content, seg.room)
        for sub_idx, (part_content, part_room) in enumerate(sub_pairs):
            outcome = parse_cell_content(
                part_content,
                default_parity=default_parity,
                default_subgroup=seg.subgroup_label,
            )
            if outcome.defer_reason is not None:
                deferred.append(
                    DeferredCellRecord(
                        source_file_id=source_meta.file_id,
                        source_url=source_meta.source_url,
                        faculty=source_meta.faculty,
                        group_code=source_meta.group_code,
                        page_number=page_number,
                        row_index=row_index,
                        day_of_week=day_ctx.day_of_week,
                        lesson_date=lesson_date,
                        pair_number_raw=slot_ctx.raw_slot,
                        raw_text=part_content,
                        raw_room=part_room,
                        reason=outcome.defer_reason,
                        details=outcome.defer_details,
                    )
                )
                continue
            room_info = resolve_room_info(part_room, buildings_by_number)
            for entry in outcome.entries:
                lessons.append(
                    LessonRecord(
                        lesson_id=_make_lesson_id(
                            source_meta.file_id,
                            page_number,
                            row_index,
                            seg_idx,
                            sub_idx,
                            entry.week_parity,
                        ),
                        source_file_id=source_meta.file_id,
                        source_url=source_meta.source_url,
                        faculty=source_meta.faculty,
                        education_level=source_meta.education_level,
                        group_code=source_meta.group_code,
                        day_of_week=day_ctx.day_of_week,
                        weekday_index=day_ctx.weekday_index,
                        lesson_date=lesson_date,
                        week_parity=entry.week_parity,
                        pair_number=slot_ctx.pair_number,
                        start_time=start_time,
                        end_time=end_time,
                        subject=entry.subject,
                        lesson_type=entry.lesson_type,
                        teacher=entry.teacher,
                        subgroup=entry.subgroup,
                        room=room_info,
                        raw_cell_text=entry.raw_text,
                    )
                )
