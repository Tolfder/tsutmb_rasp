from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.schemas import GroupListItemOut, GroupViewOut
from backend.app.services.group_view import build_group_view
from backend.storage.db import get_session
from backend.storage.models import Group

router = APIRouter(prefix="/groups", tags=["groups"])


@router.get("", response_model=list[GroupListItemOut])
def list_groups(session: Session = Depends(get_session)) -> list[GroupListItemOut]:
    groups = list(session.execute(select(Group).order_by(Group.group_code)).scalars())
    return [
        GroupListItemOut(
            group_code=group.group_code,
            faculty=group.faculty,
            faculty_slug=group.faculty_slug,
            education_level=group.education_level,
            source_url=group.source_url,
            lessons_count=group.lessons_count,
            deferred_cells_count=group.deferred_cells_count,
        )
        for group in groups
    ]


@router.get("/{group_code:path}", response_model=GroupViewOut)
def group_view(group_code: str, session: Session = Depends(get_session)) -> GroupViewOut:
    group = session.get(Group, group_code)
    if group is None:
        raise HTTPException(status_code=404, detail="группа не найдена")
    return build_group_view(session, group)