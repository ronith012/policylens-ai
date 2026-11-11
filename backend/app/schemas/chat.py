import uuid
from datetime import datetime

from pydantic import BaseModel


class ChatQuestionIn(BaseModel):
    question: str


class ChatCitationOut(BaseModel):
    source_page: int | None
    source_clause_excerpt: str


class ChatMessageOut(BaseModel):
    id: uuid.UUID
    role: str
    content: str
    confidence_label: str | None
    citations: list[ChatCitationOut]
    created_at: datetime
