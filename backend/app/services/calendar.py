from datetime import date, timedelta

from sqlalchemy.orm import Session

from backend.app.schemas import CalendarDayOut
from backend.app.services.parity import parity_for_date, parity_label


def build_calendar(session: Session, start: date, end: date) -> list[CalendarDayOut]:
    days: list[CalendarDayOut] = []
    current = start
    while current <= end:
        parity = parity_for_date(session, current)
        days.append(
            CalendarDayOut(
                date=current.isoformat(),
                weekday_index=current.weekday() + 1,
                parity=parity,
                parity_label=parity_label(parity),
            )
        )
        current += timedelta(days=1)
    return days