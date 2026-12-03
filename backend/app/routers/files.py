import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.deps import get_current_user, get_optional_user
from app.database import get_db
from app.models import Attachment, Bid, BidStatus, Role, TenderStatus, User
from app.schemas import AttachmentOut
from app.services.audit import log_action
from app.services.lifecycle import bids_opened, can_manage, ensure_status, get_tender_or_404, is_member, now

router = APIRouter(prefix="/api", tags=["Файлы"])
ALLOWED = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".odt", ".ods", ".txt", ".zip", ".png", ".jpg", ".jpeg"}


def upload_dir() -> Path:
    path = Path(settings.upload_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path


async def _save(file: UploadFile) -> tuple[str, int]:
    """Проверяет расширение и размер, сохраняет файл; возвращает (имя на диске, размер)."""
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Недопустимый тип файла {ext or '(нет)'}")
    content = await file.read()
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            f"Размер файла превышает {settings.max_upload_mb} МБ")
    if not content:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Файл пустой")
    stored = f"{uuid.uuid4().hex}{ext}"
    (upload_dir() / stored).write_bytes(content)
    return stored, len(content)


@router.get("/tenders/{tender_id}/files", response_model=list[AttachmentOut])
async def tender_files(tender_id: int, db: AsyncSession = Depends(get_db),
                       user: User | None = Depends(get_optional_user)):
    tender = await get_tender_or_404(db, tender_id, user)
    q = select(Attachment).where(Attachment.tender_id == tender.id).order_by(Attachment.id)
    return (await db.execute(q)).scalars().all()


@router.post("/tenders/{tender_id}/files", response_model=AttachmentOut, status_code=201)
async def upload_tender_file(tender_id: int, file: UploadFile = File(...), db: AsyncSession = Depends(get_db),
                             user: User = Depends(get_current_user)):
    tender = await get_tender_or_404(db, tender_id, user)
    if user.role == Role.SUPPLIER or not can_manage(tender, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Документацию загружает организатор")
    ensure_status(tender, TenderStatus.DRAFT, TenderStatus.PUBLISHED)
    stored, size = await _save(file)
    att = Attachment(tender_id=tender.id, filename=file.filename, stored_name=stored, size=size, uploaded_by=user.id)
    db.add(att)
    await db.flush()
    log_action(db, user.id, "upload", "tender", tender.id, file.filename or "")
    await db.commit()
    return att


@router.post("/bids/{bid_id}/files", response_model=AttachmentOut, status_code=201)
async def upload_bid_file(bid_id: int, file: UploadFile = File(...), db: AsyncSession = Depends(get_db),
                          user: User = Depends(get_current_user)):
    bid = await db.get(Bid, bid_id)
    if bid is None or user.organization is None or bid.organization_id != user.organization.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Заявка не найдена")
    tender = await get_tender_or_404(db, bid.tender_id, user)
    ensure_status(tender, TenderStatus.PUBLISHED)
    if tender.bids_deadline <= now() or bid.status != BidStatus.SUBMITTED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Заявку уже нельзя изменить")
    stored, size = await _save(file)
    att = Attachment(bid_id=bid.id, filename=file.filename, stored_name=stored, size=size, uploaded_by=user.id)
    db.add(att)
    await db.flush()
    log_action(db, user.id, "upload", "bid", bid.id, file.filename or "")
    await db.commit()
    return att


@router.get("/files/{file_id}")
async def download(file_id: int, db: AsyncSession = Depends(get_db), user: User | None = Depends(get_optional_user)):
    """Скачивание файла с проверкой прав: документы заявки видны владельцу,
    а организатору и комиссии — только после окончания приёма заявок."""
    att = await db.get(Attachment, file_id)
    if att is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Файл не найден")
    if att.tender_id is not None:
        await get_tender_or_404(db, att.tender_id, user)
    else:
        bid = await db.get(Bid, att.bid_id)
        if user is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Требуется авторизация")
        tender = await get_tender_or_404(db, bid.tender_id, user)
        own = user.organization is not None and user.organization.id == bid.organization_id
        reviewer = (can_manage(tender, user) and user.role != Role.SUPPLIER) or is_member(tender, user)
        if not own and not (reviewer and bids_opened(tender)):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Нет доступа к файлу")
    path = upload_dir() / att.stored_name
    if not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Файл отсутствует в хранилище")
    return FileResponse(path, filename=att.filename)


@router.delete("/files/{file_id}", status_code=204)
async def delete_file(file_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    att = await db.get(Attachment, file_id)
    if att is None or att.uploaded_by != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Файл не найден")
    tender_id = att.tender_id or (await db.get(Bid, att.bid_id)).tender_id
    tender = await get_tender_or_404(db, tender_id, user)
    if att.tender_id is not None:
        ensure_status(tender, TenderStatus.DRAFT, TenderStatus.PUBLISHED)
    elif tender.status != TenderStatus.PUBLISHED or tender.bids_deadline <= now():
        raise HTTPException(status.HTTP_409_CONFLICT, "Срок приёма заявок истёк")
    (upload_dir() / att.stored_name).unlink(missing_ok=True)
    log_action(db, user.id, "delete_file", "attachment", att.id, att.filename)
    await db.delete(att)
    await db.commit()
