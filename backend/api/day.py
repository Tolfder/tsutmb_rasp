from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.schemas import DayViewOut
from backend.app.services.day_builder import build_day_view
from backend.storage.db import get_session
from backend.storage.models import Group

router = APIRouter(prefix="/groups", tags=["day"])


@router.get("/{group_code:path}/day", response_model=DayViewOut)
def day_view(group_code: str, date_str: str | None = None,
    session: Session = Depends(get_session),
) -> DayViewOut:
    group = session.get(Group, group_code)
    if group is None:
        raise HTTPException(status_code=404, detail="группа не найдена")
    if date_str is None:
        selected = date.today()
    else:
        try:
            selected = date.fromisoformat(date_str)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="неверная дата") from exc
    return build_day_view(session, group, selected)