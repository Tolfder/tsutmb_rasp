from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.schemas import CalendarDayOut
from backend.app.services.calendar import build_calendar
from backend.storage.db import get_session

router = APIRouter(tags=["calendar"])


@router.get("/calendar", response_model=list[CalendarDayOut])
def calendar(
    from_date: str,
    to_date: str,
    session: Session = Depends(get_session),
) -> list[CalendarDayOut]:
    try:
        start = date.fromisoformat(from_date)
        end = date.fromisoformat(to_date)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="неверная дата") from exc
    if end < start:
        raise HTTPException(status_code=422, detail="конец раньше начала")
    return build_calendar(session, start, end)