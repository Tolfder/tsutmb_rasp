from datetime import date
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.storage.models import WeekInterval

Parity = Literal["odd", "even"]

PARITY_LABELS: dict[Parity, str] = {
    "odd": "нечётная неделя",
    "even": "чётная неделя",
}
UNDEFINED_LABEL = "неделя не определена"


def find_interval(session: Session, target: date) -> WeekInterval | None:
    stmt = (
        select(WeekInterval)
        .where(WeekInterval.start_date <= target)
        .where(WeekInterval.end_date >= target)
    )
    return session.execute(stmt).scalar_one_or_none()


def parity_for_date(session: Session, target: date) -> Parity | None:
    interval = find_interval(session, target)
    if interval is None:
        return None
    if interval.parity == "odd":
        return "odd"
    if interval.parity == "even":
        return "even"
    return None


def parity_label(parity: Parity | None) -> str:
    if parity is None:
        return UNDEFINED_LABEL
    return PARITY_LABELS[parity]