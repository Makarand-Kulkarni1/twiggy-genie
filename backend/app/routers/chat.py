"""Genie chat: POST /api/chat streams the agent's work as Server-Sent Events.

Event types (each is one `data: {json}` line):
  conversation  {id}                                  first event; reuse the id for the next message
  text          {delta}                               assistant text as it is generated
  tool_call     {id, name, args}                      the agent is calling an MCP tool
  tool_result   {id, name, is_error, result, guardrail?}   its result; `guardrail` is set when a rule refused the call
  cart          {cart}                                the live cart after anything that changes it
  done          {usage, tool_calls, latency_ms}
  error         {message}
"""
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from google.genai import types

from .. import agent
from ..config import settings
from ..db import get_db
from ..deps import bearer, get_current_user
from ..errors import CommerceError
from ..llm import GeminiLLM
from ..memory import preference_summary
from ..models import User
from ..models_chat import ChatMessage, Conversation

router = APIRouter(prefix="/api", tags=["genie"])

_llm: GeminiLLM | None = None


def get_llm():
    """A dependency so tests can swap in a scripted model."""
    global _llm
    if not settings.gemini_api_key:
        raise HTTPException(503, "GEMINI_API_KEY is not configured on the server")
    if _llm is None:
        fallbacks = [m.strip() for m in settings.gemini_fallback_models.split(",") if m.strip()]
        _llm = GeminiLLM(settings.gemini_api_key, settings.gemini_model, settings.gemini_thinking_level,
                         fallbacks, settings.gemini_timeout_seconds)
    return _llm


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = None
    # Optional hint from the app, e.g. "Local time 8:40 PM (evening). Mumbai: 27C, light rain." Untrusted and capped.
    context: str | None = Field(default=None, max_length=500)


@router.post("/chat")
async def chat(
    body: ChatIn,
    creds: HTTPAuthorizationCredentials = Depends(bearer),
    user: User = Depends(get_current_user),
    llm=Depends(get_llm),
):
    user_id, token = user.id, creds.credentials

    async def stream():
        try:
            async for event in agent.run_turn(
                user_id=user_id, token=token, conversation_id=body.conversation_id, message=body.message, llm=llm,
                context=body.context,
            ):
                yield f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"
        except CommerceError as e:
            yield f"data: {json.dumps({'type': 'error', 'message': e.message})}\n\n"

    return StreamingResponse(
        stream(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/conversations")
def list_conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Conversation).where(Conversation.user_id == user.id).order_by(Conversation.updated_at.desc()).limit(30)
    ).all()
    return [{"id": c.id, "title": c.title, "updated_at": c.updated_at} for c in rows]


@router.get("/conversations/{conversation_id}/messages")
def conversation_messages(conversation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The conversation in UI-friendly form, so a page reload can redraw the chat and its tool trace."""
    conv = db.get(Conversation, conversation_id)
    if conv is None or conv.user_id != user.id:
        raise CommerceError("CONVERSATION_NOT_FOUND", "No such conversation", 404)
    out = []
    for row in db.scalars(select(ChatMessage).where(ChatMessage.conversation_id == conv.id).order_by(ChatMessage.id)):
        content = types.Content.model_validate(row.content)
        for p in content.parts or []:
            if p.function_call:
                out.append({"role": "tool_call", "name": p.function_call.name, "args": p.function_call.args})
            elif p.function_response:
                out.append({"role": "tool_result", "name": p.function_response.name, "result": p.function_response.response})
            elif p.text:
                out.append({"role": "user" if content.role == "user" else "assistant", "text": p.text})
    return out


@router.get("/memory")
def what_genie_remembers(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The preference memory (G2) the agent sees, so the UI can show it: facts computed from past orders."""
    summary = preference_summary(db, user)
    return {"summary": summary, "lines": [l.lstrip("- ").strip() for l in summary.splitlines() if l.strip()]}