from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.conversation import Conversation, ConversationMessage


class ConversationNotFoundError(Exception):
    """Raised when a conversation does not exist or does not belong to the user."""


def _derive_title(first_message: str) -> str:
    collapsed = " ".join(first_message.strip().split())
    return collapsed[:80] if len(collapsed) > 80 else collapsed


def create_conversation(
    db: Session,
    user_id: UUID,
    *,
    title: str | None = None,
) -> Conversation:
    conv = Conversation(user_id=user_id, title=title)
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


def get_user_conversation(
    db: Session,
    user_id: UUID,
    conversation_id: UUID,
) -> Conversation:
    stmt = (
        select(Conversation)
        .where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
        )
        .options(selectinload(Conversation.messages))
        .execution_options(populate_existing=True)
    )
    conv = db.execute(stmt).scalar_one_or_none()
    if conv is None:
        raise ConversationNotFoundError("Conversation not found.")
    return conv


def list_user_conversations(
    db: Session,
    user_id: UUID,
    *,
    limit: int = 50,
    offset: int = 0,
) -> tuple[int, list[Conversation]]:
    base_stmt = select(Conversation).where(Conversation.user_id == user_id)
    total = int(
        db.execute(select(func.count()).select_from(base_stmt.subquery())).scalar_one()
    )
    items = list(
        db.execute(
            base_stmt.order_by(Conversation.updated_at.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return total, items


def append_message(
    db: Session,
    conversation: Conversation,
    *,
    role: str,
    content: str,
    tool_calls: list[dict[str, Any]] | None = None,
) -> ConversationMessage:
    if not conversation.title and role == "user":
        conversation.title = _derive_title(content)

    msg = ConversationMessage(
        conversation_id=conversation.id,
        role=role,
        content=content,
        tool_calls=tool_calls,
    )
    conversation.updated_at = datetime.now(timezone.utc)
    db.add(msg)
    db.add(conversation)
    db.commit()
    db.refresh(msg)
    return msg


def delete_user_conversation(
    db: Session,
    user_id: UUID,
    conversation_id: UUID,
) -> None:
    conv = get_user_conversation(db, user_id, conversation_id)
    db.delete(conv)
    db.commit()
