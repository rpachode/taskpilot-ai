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
    priority = Column(String(20), default="Medium")  # High, Medium, Low
    status = Column(String(20), default="To Do")     # To Do, In Progress, Done
    deadline = Column(String(50), nullable=True)     # ISO format YYYY-MM-DD or YYYY-MM-DD HH:MM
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