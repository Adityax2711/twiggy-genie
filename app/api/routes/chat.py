from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.agent.orchestrator import run_agent_stream
from app.api.deps import bearer_scheme, get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.chat import (
    ChatStreamRequest,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationSummaryResponse,
)
from app.services.conversation_service import (
    ConversationNotFoundError,
    delete_user_conversation,
    get_user_conversation,
    list_user_conversations,
)

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("/stream")
async def stream_chat(
    payload: ChatStreamRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Validate conversation ownership before starting the SSE stream so 404 is returned cleanly.
    if payload.conversation_id is not None:
        try:
            get_user_conversation(db, current_user.id, payload.conversation_id)
        except ConversationNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc

    llm_client_factory = getattr(request.app.state, "llm_client_factory", None)
    llm_client = llm_client_factory() if callable(llm_client_factory) else None
    mcp_client_factory = getattr(request.app.state, "mcp_client_factory", None)

    event_stream = run_agent_stream(
        db=db,
        user_id=current_user.id,
        bearer_token=credentials.credentials,
        user_message=payload.message,
        conversation_id=payload.conversation_id,
        llm_client=llm_client,
        mcp_client_factory=mcp_client_factory,
    )

    return StreamingResponse(
        event_stream,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get(
    "/conversations",
    response_model=ConversationListResponse,
    status_code=status.HTTP_200_OK,
)
def list_conversations(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationListResponse:
    total, items = list_user_conversations(
        db,
        current_user.id,
        limit=limit,
        offset=offset,
    )
    return ConversationListResponse(
        total=total,
        items=[ConversationSummaryResponse.model_validate(c) for c in items],
    )


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailResponse,
    status_code=status.HTTP_200_OK,
)
def read_conversation(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationDetailResponse:
    try:
        conv = get_user_conversation(db, current_user.id, conversation_id)
    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return ConversationDetailResponse.model_validate(conv)


@router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_conversation(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    try:
        delete_user_conversation(db, current_user.id, conversation_id)
    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
