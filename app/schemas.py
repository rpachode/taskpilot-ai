from typing import List, Optional
from pydantic import BaseModel, EmailStr, Field


# --- Auth Schemas ---
class UserRegister(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=6)
    role: Optional[str] = "user"  # First registered user automatically becomes admin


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


# --- AI Extraction & Summarization Schemas ---
class TextAnalyzeRequest(BaseModel):
    text: str = Field(..., min_length=10)
    source_type: str = "email"  # email, message, transcript
    title: Optional[str] = "Untitled Note"


class ExtractedTaskItem(BaseModel):
    title: str
    description: Optional[str] = ""
    priority: str = "Medium"  # High, Medium, Low
    deadline: Optional[str] = None
    assignee: Optional[str] = None
    missing_info: Optional[str] = None


class ExtractionResponse(BaseModel):
    summary: str
    key_info: List[str]
    tasks: List[ExtractedTaskItem]
    ai_mode: str  # "gemini" or "mock"


class SummaryResponse(BaseModel):
    summary: str
    bullet_points: List[str]
    sentiment: str
    ai_mode: str


# --- MOM Schemas ---
class MOMActionItem(BaseModel):
    task: str
    owner: Optional[str] = "Unassigned"
    deadline: Optional[str] = None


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
    deadline: Optional[str] = None
    assignee: Optional[str] = None
    source_ref: Optional[str] = "Manual Entry"


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    deadline: Optional[str] = None
    assignee: Optional[str] = None


class TaskOut(BaseModel):
    id: int
    title: str
    description: Optional[str]
    priority: str
    status: str
    deadline: Optional[str]
    assignee: Optional[str]
    source_ref: Optional[str]

    class Config:
        from_attributes = True


# --- RAG Schema ---
class AskRequest(BaseModel):
    question: str = Field(..., min_length=3)