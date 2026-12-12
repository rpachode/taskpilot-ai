from typing import List, Optional
from pydantic import BaseModel, EmailStr, Field


# --- Auth Schemas ---
class UserRegister(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=6)
    role: Optional[str] = "user"


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    role: str

    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# --- Unified Smart Inbox & AI Schemas ---
class TextAnalyzeRequest(BaseModel):
    text: str = Field(..., min_length=5)
    source_type: Optional[str] = "auto"
    title: Optional[str] = ""


class ExtractedTaskItem(BaseModel):
    title: str
    description: Optional[str] = ""
    priority: str = "Medium"  # Critical, High, Medium, Low
    category: Optional[str] = "General"
    deadline: Optional[str] = None
    assignee: Optional[str] = None
    missing_info: Optional[str] = None


class MOMActionItem(BaseModel):
    task: str
    owner: Optional[str] = None
    deadline: Optional[str] = None


class MOMBlock(BaseModel):
    meeting_title: str
    meeting_date: Optional[str] = None
    attendees: List[str] = []
    agenda: str = ""
    discussion_summary: str = ""
    decisions: List[str] = []
    action_items: List[MOMActionItem] = []


class UnifiedAnalysisResponse(BaseModel):
    detected_type: str  # "email", "whatsapp_chat", "message", or "meeting_transcript"
    summary: str
    key_info: List[str]
    tasks: List[ExtractedTaskItem]
    is_meeting: bool = False
    mom: Optional[MOMBlock] = None
    mom_id: Optional[int] = None
    source_ref: str = ""
    ai_mode: str  # "gemini" or "DEMO MODE - not real AI"
    model_used: str = "gemini-2.5-flash"


# --- Legacy-compatible Schemas ---
class ExtractionResponse(BaseModel):
    summary: str
    key_info: List[str]
    tasks: List[ExtractedTaskItem]
    ai_mode: str


class SummaryResponse(BaseModel):
    summary: str
    bullet_points: List[str]
    sentiment: str
    ai_mode: str


class MOMResponse(BaseModel):
    id: Optional[int] = None
    meeting_title: str
    meeting_date: Optional[str] = None
    attendees: List[str]
    agenda: str
    discussion_summary: str
    decisions: List[str]
    action_items: List[MOMActionItem]
    ai_mode: str


# --- Task CRUD Schemas ---
class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1)
    description: Optional[str] = ""
    priority: str = "Medium"
    status: str = "To Do"
    category: Optional[str] = "General"
    deadline: Optional[str] = None
    assignee: Optional[str] = None
    source_ref: Optional[str] = "Manual Entry"


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    category: Optional[str] = None
    deadline: Optional[str] = None
    assignee: Optional[str] = None


class TaskOut(BaseModel):
    id: int
    title: str
    description: Optional[str]
    priority: str
    status: str
    category: Optional[str]
    deadline: Optional[str]
    assignee: Optional[str]
    source_ref: Optional[str]

    class Config:
        from_attributes = True


# --- Webhook Ingest & Inbox Schemas ---
class WebhookIngestRequest(BaseModel):
    source: str = "n8n-email"
    subject: str = Field(..., min_length=1)
    content: str = Field(..., min_length=5)


class InboxItemOut(BaseModel):
    id: int
    source: str
    subject: str
    content: str
    detected_type: str
    summary: Optional[str]
    analysis_json: str
    status: str

    class Config:
        from_attributes = True


# --- RAG Schema ---
class AskRequest(BaseModel):
    question: str = Field(..., min_length=3)