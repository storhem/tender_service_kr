from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_optional_user, require_roles
from app.database import get_db
from app.models import Question, Role, TenderStatus, User
from app.schemas import AnswerIn, QuestionIn, QuestionOut
from app.services.audit import log_action
from app.services.lifecycle import can_manage, ensure_status, get_tender_or_404, now

router = APIRouter(prefix="/api", tags=["Разъяснения"])


@router.get("/tenders/{tender_id}/questions", response_model=list[QuestionOut])
async def list_questions(tender_id: int, db: AsyncSession = Depends(get_db),
                         user: User | None = Depends(get_optional_user)):
    tender = await get_tender_or_404(db, tender_id, user)
    rows = (await db.execute(select(Question).where(Question.tender_id == tender.id)
                             .order_by(Question.created_at))).scalars().all()
    return [QuestionOut.model_validate(q).model_copy(update={"is_mine": user is not None and q.author_id == user.id})
            for q in rows]


@router.post("/tenders/{tender_id}/questions", response_model=QuestionOut, status_code=201)
async def ask(tender_id: int, data: QuestionIn, db: AsyncSession = Depends(get_db),
              user: User = Depends(require_roles(Role.SUPPLIER))):
    tender = await get_tender_or_404(db, tender_id, user)
    ensure_status(tender, TenderStatus.PUBLISHED)
    if tender.bids_deadline <= now():
        raise HTTPException(status.HTTP_409_CONFLICT, "Срок приёма заявок истёк")
    q = Question(tender_id=tender.id, author_id=user.id, text=data.text)
    db.add(q)
    await db.flush()
    log_action(db, user.id, "ask", "tender", tender.id, data.text[:200])
    await db.commit()
    return QuestionOut.model_validate(q).model_copy(update={"is_mine": True})


@router.post("/questions/{question_id}/answer", response_model=QuestionOut)
async def answer(question_id: int, data: AnswerIn, db: AsyncSession = Depends(get_db),
                 user: User = Depends(require_roles(Role.ADMIN, Role.ORGANIZER))):
    q = await db.get(Question, question_id)
    if q is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Вопрос не найден")
    tender = await get_tender_or_404(db, q.tender_id, user)
    if not can_manage(tender, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Отвечать может только организатор тендера")
    q.answer, q.answered_at = data.answer, now()
    log_action(db, user.id, "answer", "tender", tender.id, data.answer[:200])
    await db.commit()
    return q
