from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.schemas import DeferredCellOut, QAReportOut, RejectedFileOut
from backend.storage.models import DeferredCell, RejectedFile


def build_qa_report(session: Session) -> QAReportOut:
    deferred = list(session.execute(select(DeferredCell).order_by(DeferredCell.id)).scalars())
    rejected = list(session.execute(select(RejectedFile).order_by(RejectedFile.file_id)).scalars())
    by_reason: dict[str, int] = {}
    for cell in deferred:
        by_reason[cell.reason] = by_reason.get(cell.reason, 0) + 1
    deferred_count = session.scalar(select(func.count()).select_from(DeferredCell)) or 0
    rejected_count = session.scalar(select(func.count()).select_from(RejectedFile)) or 0
    return QAReportOut(
        rejected_files_count=rejected_count,
        deferred_cells_count=deferred_count,
        deferred_by_reason=by_reason,
        deferred_cells=[
            DeferredCellOut(
                source_file_id=cell.source_file_id,
                source_url=cell.source_url,
                faculty=cell.faculty,
                group_code=cell.group_code,
                page_number=cell.page_number,
                row_index=cell.row_index,
                day_of_week=cell.day_of_week,
                pair_number_raw=cell.pair_number_raw,
                raw_text=cell.raw_text,
                raw_room=cell.raw_room,
                reason=cell.reason,
                details=cell.details,
            )
            for cell in deferred
        ],
        rejected_files=[
            RejectedFileOut(
                file_id=item.file_id,
                faculty=item.faculty,
                group_code=item.group_code,
                source_url=item.source_url,
                status=item.status,
                reason=item.reason,
            )
            for item in rejected
        ],
    )