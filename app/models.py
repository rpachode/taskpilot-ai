from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from app.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    email = Column(String(150), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(String(20), default="user")  # "user" or "admin"
    created_at = Column(DateTime, default=datetime.utcnow)

    tasks = relationship("Task", back_populates="owner", cascade="all, delete-orphan")
    documents = relationship("Document", back_populates="owner", cascade="all, delete-orphan")
    moms = relationship("MOM", back_populates="owner", cascade="all, delete-orphan")
    inbox_items = relationship("InboxItem", back_populates="owner", cascade="all, delete-orphan")


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    source_type = Column(String(50), default="email")  # email, message, transcript
    title = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)
    summary = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    owner = relationship("User", back_populates="documents")


class Task(Base):
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    priority = Column(String(20), default="Medium")  # Critical, High, Medium, Low
    status = Column(String(20), default="To Do")     # To Do, In Progress, Done
    category = Column(String(50), default="General") # Work, Meeting, Study, Engineering, General
    deadline = Column(String(50), nullable=True)     # YYYY-MM-DD or null
    assignee = Column(String(100), nullable=True)
    source_ref = Column(String(200), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    owner = relationship("User", back_populates="tasks")


class MOM(Base):
    __tablename__ = "moms"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    meeting_title = Column(String(255), nullable=False)
    meeting_date = Column(String(50), nullable=True)
    attendees = Column(Text, nullable=True)          # JSON list string
    agenda = Column(Text, nullable=True)
    discussion_summary = Column(Text, nullable=True)
    decisions = Column(Text, nullable=True)          # JSON list string
    action_items = Column(Text, nullable=True)       # JSON list string
    created_at = Column(DateTime, default=datetime.utcnow)

    owner = relationship("User", back_populates="moms")


class InboxItem(Base):
    __tablename__ = "inbox_items"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    source = Column(String(50), default="webhook")
    subject = Column(String(255), nullable=False)
    content = Column(Text, nullable=False)
    detected_type = Column(String(50), default="email")
    summary = Column(Text, nullable=True)
    analysis_json = Column(Text, nullable=False)     # Full UnifiedAnalysisResponse JSON
    status = Column(String(30), default="Pending review")  # Pending review, Reviewed
    created_at = Column(DateTime, default=datetime.utcnow)

    owner = relationship("User", back_populates="inbox_items")