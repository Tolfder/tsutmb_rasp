from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.schemas import RoomOccupancyOut
from backend.app.services.room_occupancy import room_occupancy as build_occupancy
from backend.storage.db import get_session

router = APIRouter(prefix="/rooms", tags=["rooms"])


@router.get("/occupancy", response_model=RoomOccupancyOut)
def room_occupancy(
    code: str,
    date_str: str | None = None,
    session: Session = Depends(get_session),
) -> RoomOccupancyOut:
    if date_str is None:
        target = date.today()
    else:
        try:
            target = date.fromisoformat(date_str)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="неверная дата") from exc
    return build_occupancy(session, code, target)