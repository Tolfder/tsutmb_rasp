from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.schemas import SearchOut
from backend.app.services.search import search_lessons
from backend.storage.db import get_session

router = APIRouter(tags=["search"])


@router.get("/search", response_model=SearchOut)
def search(
    field: Literal["subject", "teacher", "room"],
    q: str = "",
    session: Session = Depends(get_session),
) -> SearchOut:
    return search_lessons(session, field, q)