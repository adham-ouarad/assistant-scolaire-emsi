from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Status = Literal["open", "in_progress", "resolved", "closed"]
Priority = Literal["low", "normal", "high"]


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    history: list[ChatMessage] = []


class Source(BaseModel):
    document: str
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


class DocumentOut(BaseModel):
    id: int
    filename: str
    category: str
    chunks: int
    created_at: datetime
    doc_type: str | None = None
    source_url: str | None = None


class TicketCreate(BaseModel):
    student_name: str = Field(min_length=1, max_length=128)
    student_email: str | None = None
    subject: str = Field(min_length=1, max_length=255)
    question: str = Field(min_length=1)
    ai_answer: str | None = None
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
