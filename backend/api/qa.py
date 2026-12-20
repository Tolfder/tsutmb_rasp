from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.schemas import QAReportOut
from backend.app.services.qa_report import build_qa_report
from backend.storage.db import get_session

router = APIRouter(prefix="/qa", tags=["qa"])


@router.get("/report", response_model=QAReportOut)
def qa_report(session: Session = Depends(get_session)) -> QAReportOut:
    return build_qa_report(session)