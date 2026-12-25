from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Status = Literal["open", "in_progress", "resolved", "closed"]
Priority = Literal["low", "normal", "high"]


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=8000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    history: list[ChatMessage] = Field(default=[], max_length=40)


class Source(BaseModel):
    document: str
    document_id: int | None = None
    open_url: str | None = None  # signed link, see files.open_url
    score: float
    excerpt: str
    category: str | None = None
    doc_type: str | None = None
    source_url: str | None = None


class ChatResponse(BaseModel):
    answer: str
    sources: list[Source]
    confident: bool
    suggest_ticket: bool
    general: bool = False                # from the model's own knowledge, not from the documents
    verified: str | None = None          # ok | partial | reject (app/verify.py), None if not checked
    unsupported: list[str] = []          # answer sentences not found in the documents
    log_id: int | None = None            # for the 👍 / 👎 buttons (app/feedback.py)
    feedback_key: str | None = None


class DocumentOut(BaseModel):
    id: int
    filename: str
    category: str
    chunks: int
    created_at: datetime
    doc_type: str | None = None
    source_url: str | None = None
    has_file: bool = False
    open_url: str | None = None


class TicketCreate(BaseModel):
    student_name: str = Field(min_length=1, max_length=128)
    student_email: str | None = Field(default=None, max_length=254)
    subject: str = Field(min_length=1, max_length=255)
    question: str = Field(min_length=1, max_length=5000)
    ai_answer: str | None = Field(default=None, max_length=10000)
    category: str = "general"
    priority: Priority = "normal"


class TicketUpdate(BaseModel):
    status: Status | None = None
    priority: Priority | None = None
    staff_response: str | None = None


class TicketOut(BaseModel):
    model_config = {"from_attributes": True}
    id: int
    student_name: str
    student_email: str | None
    subject: str
    question: str
    ai_answer: str | None
    category: str
    priority: str
    status: str
    staff_response: str | None
    created_at: datetime
    updated_at: datetime
