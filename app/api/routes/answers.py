"""Answers the team writes itself. This closes the loop on unanswered questions."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.dependencies import require_admin
from app.db.session import get_db
from app.models import Message, QAEntry, User
from app.schemas.growth import QACreate, QAFields, QAResponse
from app.services import documents
from app.services.usage import audit

router = APIRouter(prefix="/answers", tags=["Answers"])


def _own(db: Session, admin: User, entry_id: int) -> QAEntry:
    entry = db.scalar(
        select(QAEntry).where(QAEntry.id == entry_id, QAEntry.tenant_id == admin.tenant_id)
    )
    if not entry:
        raise HTTPException(status_code=404, detail="Answer not found")
    return entry


def _index(db: Session, admin: User, entry: QAEntry) -> None:
    documents.upsert_text(
        db, admin.tenant, f"qa:{entry.id}", entry.question[:190],
        f"سؤال: {entry.question}\nالإجابة: {entry.answer}",
    )


@router.get("", response_model=list[QAResponse])
def list_answers(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return db.scalars(
        select(QAEntry).where(QAEntry.tenant_id == admin.tenant_id).order_by(QAEntry.id.desc())
    ).all()


@router.post("", response_model=QAResponse, status_code=201)
def add_answer(
    data: QACreate, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    """`message_id` is the unanswered reply this settles; the same question asked by other
    visitors leaves the list as well."""
    entry = QAEntry(tenant_id=admin.tenant_id, question=data.question, answer=data.answer)
    db.add(entry)
    db.flush()
    if data.message_id is not None:
        _resolve(db, admin.tenant_id, data.message_id)
    audit(db, admin.tenant_id, "answer.added", data.question, admin.id)
    try:
        _index(db, admin, entry)  # commits everything together
    except HTTPException:
        db.rollback()
        raise
    return entry


@router.put("/{entry_id}", response_model=QAResponse)
def edit_answer(
    entry_id: int,
    data: QAFields,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    entry = _own(db, admin, entry_id)
    entry.question, entry.answer = data.question, data.answer
    audit(db, admin.tenant_id, "answer.updated", data.question, admin.id)
    _index(db, admin, entry)
    db.commit()
    return entry


@router.delete("/{entry_id}")
def delete_answer(
    entry_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    entry = _own(db, admin, entry_id)
    document = documents.find_external(db, admin.tenant_id, f"qa:{entry.id}")
    if document:
        documents.delete(db, document, admin.id)  # removes the entry too
    else:
        db.delete(entry)
        db.commit()
    return {"message": "Answer deleted"}


@router.post("/dismiss/{message_id}")
def dismiss_question(
    message_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    """Take a question off the unanswered list without answering it."""
    if not _resolve(db, admin.tenant_id, message_id):
        raise HTTPException(status_code=404, detail="Message not found")
    db.commit()
    return {"message": "Dismissed"}


def _question_of(reply_conversation, reply_id):
    return (
        select(func.max(Message.id))
        .where(
            Message.conversation_id == reply_conversation,
            Message.role == "user",
            Message.id < reply_id,
        )
    )


def _resolve(db: Session, tenant_id: int, message_id: int) -> bool:
    reply = db.scalar(
        select(Message).where(
            Message.id == message_id, Message.tenant_id == tenant_id, Message.grounded.is_(False)
        )
    )
    if reply is None:
        return False
    asked_id = db.scalar(_question_of(reply.conversation_id, reply.id))
    asked = db.get(Message, asked_id) if asked_id else None
    ids = {reply.id}
    if asked:
        same = db.scalars(
            select(Message).where(
                Message.tenant_id == tenant_id, Message.role == "user",
                Message.content == asked.content,
            ).limit(500)
        ).all()
        for question in same:
            following = db.scalar(
                select(func.min(Message.id)).where(
                    Message.conversation_id == question.conversation_id,
                    Message.role == "assistant",
                    Message.id > question.id,
                )
            )
            if following:
                ids.add(following)
    db.execute(update(Message).where(Message.id.in_(ids)).values(resolved=True))
    return True
