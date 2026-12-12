import io
import json
from datetime import datetime, timedelta
from typing import List, Optional
from fastapi import FastAPI, Depends, HTTPException, status, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from docx import Document as DocxDocument

from app.database import engine, Base, get_db
from app.models import User, Document, Task, MOM
from app.schemas import (
    UserRegister, UserLogin, UserOut, TokenResponse,
    TextAnalyzeRequest, ExtractionResponse, SummaryResponse, MOMResponse,
    TaskCreate, TaskUpdate, TaskOut, AskRequest
)
from app.auth import (
    hash_password, verify_password, create_access_token,
    get_current_user, get_admin_user
)
from app.ai_service import analyze_and_extract, summarize_text, generate_mom
from app.rag_service import answer_with_rag

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="TaskPilot AI",
    description="From scattered conversations to organized action.",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def serve_frontend():
    return FileResponse("static/index.html")


@app.get("/api/health")
def health_check():
    return {"status": "ok", "app": "TaskPilot AI"}


# --- AUTH & ADMIN ---
@app.post("/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegister, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    is_first_user = db.query(User).count() == 0
    assigned_role = "admin" if is_first_user else (payload.role if payload.role in ["user", "admin"] else "user")

    user = User(
        name=payload.name,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        role=assigned_role
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token({"sub": str(user.id), "role": user.role})
    return {"access_token": token, "token_type": "bearer", "user": user}


@app.post("/auth/login", response_model=TokenResponse)
def login(payload: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_access_token({"sub": str(user.id), "role": user.role})
    return {"access_token": token, "token_type": "bearer", "user": user}


@app.get("/admin/users", response_model=List[UserOut])
def list_users(admin: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    return db.query(User).all()


# --- AI EXTRACTION, SUMMARIZER & MOM ---
@app.post("/extract", response_model=ExtractionResponse)
def extract_tasks_endpoint(
    payload: TextAnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    result = analyze_and_extract(payload.text, payload.source_type)

    doc = Document(
        user_id=current_user.id,
        source_type=payload.source_type,
        title=payload.title or f"{payload.source_type.capitalize()} Note",
        content=payload.text,
        summary=result.summary
    )
    db.add(doc)
    db.commit()
    return result


@app.post("/summarize", response_model=SummaryResponse)
def summarize_endpoint(
    payload: TextAnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    result = summarize_text(payload.text, payload.source_type)

    doc = Document(
        user_id=current_user.id,
        source_type=payload.source_type,
        title=payload.title or f"Summary ({payload.source_type})",
        content=payload.text,
        summary=result.summary
    )
    db.add(doc)
    db.commit()
    return result


@app.post("/mom", response_model=MOMResponse)
def create_mom_endpoint(
    payload: TextAnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    result = generate_mom(payload.text, payload.title or "Meeting Notes")

    mom_record = MOM(
        user_id=current_user.id,
        meeting_title=result.meeting_title,
        meeting_date=result.meeting_date,
        attendees=json.dumps(result.attendees),
        agenda=result.agenda,
        discussion_summary=result.discussion_summary,
        decisions=json.dumps(result.decisions),
        action_items=json.dumps([item.model_dump() for item in result.action_items])
    )
    doc = Document(
        user_id=current_user.id,
        source_type="transcript",
        title=result.meeting_title,
        content=payload.text,
        summary=result.discussion_summary
    )
    db.add(mom_record)
    db.add(doc)
    db.commit()
    db.refresh(mom_record)

    result.id = mom_record.id
    return result


@app.get("/mom/{mom_id}/export")
def export_mom_docx(
    mom_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    mom = db.query(MOM).filter(MOM.id == mom_id, MOM.user_id == current_user.id).first()
    if not mom:
        raise HTTPException(status_code=404, detail="MOM not found")

    doc = DocxDocument()
    doc.add_heading(f"Minutes of Meeting: {mom.meeting_title}", level=1)
    doc.add_paragraph(f"Date: {mom.meeting_date or 'Needs confirmation'}")
    doc.add_paragraph(f"Attendees: {', '.join(json.loads(mom.attendees or '[]')) or 'Needs confirmation'}")

    doc.add_heading("Agenda", level=2)
    doc.add_paragraph(mom.agenda or "")

    doc.add_heading("Discussion Summary", level=2)
    doc.add_paragraph(mom.discussion_summary or "")

    doc.add_heading("Key Decisions", level=2)
    for d in json.loads(mom.decisions or "[]"):
        doc.add_paragraph(d, style="List Bullet")

    doc.add_heading("Action Items", level=2)
    for item in json.loads(mom.action_items or "[]"):
        doc.add_paragraph(
            f"{item.get('task')} — Owner: {item.get('owner') or 'Needs confirmation'} | Deadline: {item.get('deadline') or 'Needs confirmation'}",
            style="List Bullet"
        )

    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)

    filename = f"MOM_{mom.id}_{mom.meeting_title.replace(' ', '_')[:25]}.docx"
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


# --- TASKS CRUD & DASHBOARD STATS ---
PRIORITY_ORDER = {"Critical": 1, "High": 2, "Medium": 3, "Low": 4}


@app.get("/tasks", response_model=List[TaskOut])
def get_tasks(
    status: Optional[str] = Query(None),
    priority: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = db.query(Task).filter(Task.user_id == current_user.id)
    if status:
        query = query.filter(Task.status == status)
    if priority:
        query = query.filter(Task.priority == priority)
    if search:
        query = query.filter(Task.title.ilike(f"%{search}%"))

    tasks = query.all()
    tasks.sort(key=lambda t: (PRIORITY_ORDER.get(t.priority, 99), t.deadline or "9999-12-31"))
    return tasks


@app.post("/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    valid_priorities = ["Critical", "High", "Medium", "Low"]
    task = Task(
        user_id=current_user.id,
        title=payload.title,
        description=payload.description,
        priority=payload.priority if payload.priority in valid_priorities else "Medium",
        status=payload.status if payload.status in ["To Do", "In Progress", "Done"] else "To Do",
        deadline=payload.deadline or None,
        assignee=payload.assignee or None,
        source_ref=payload.source_ref or "Manual Entry"
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


@app.put("/tasks/{task_id}", response_model=TaskOut)
def update_task(
    task_id: int,
    payload: TaskUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    task = db.query(Task).filter(Task.id == task_id, Task.user_id == current_user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    update_data = payload.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(task, key, value)

    db.commit()
    db.refresh(task)
    return task


@app.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    task = db.query(Task).filter(Task.id == task_id, Task.user_id == current_user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    db.delete(task)
    db.commit()
    return None


@app.get("/dashboard/stats")
def dashboard_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    tasks = db.query(Task).filter(Task.user_id == current_user.id).all()
    docs_count = db.query(Document).filter(Document.user_id == current_user.id).count()
    today = datetime.now().strftime("%Y-%m-%d")

    return {
        "total": len(tasks),
        "todo": sum(1 for t in tasks if t.status == "To Do"),
        "in_progress": sum(1 for t in tasks if t.status == "In Progress"),
        "done": sum(1 for t in tasks if t.status == "Done"),
        "due_today": sum(1 for t in tasks if t.status != "Done" and t.deadline == today),
        "overdue": sum(1 for t in tasks if t.status != "Done" and t.deadline and t.deadline < today),
        "docs_processed": docs_count
    }


# --- REMINDERS & N8N WEBHOOK ---
@app.get("/reminders")
def get_reminders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    tasks = db.query(Task).filter(
        Task.user_id == current_user.id,
        Task.status != "Done",
        Task.deadline.isnot(None)
    ).all()

    today = datetime.now().strftime("%Y-%m-%d")
    tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")

    overdue = []
    due_soon = []

    for t in tasks:
        if not t.deadline:
            continue
        item = {
            "id": t.id,
            "title": t.title,
            "priority": t.priority,
            "deadline": t.deadline,
            "assignee": t.assignee or "Needs confirmation"
        }
        if t.deadline < today:
            item["alert_type"] = "Overdue"
            overdue.append(item)
        elif t.deadline <= tomorrow:
            item["alert_type"] = "Due within 24h"
            due_soon.append(item)

    return {
        "count": len(overdue) + len(due_soon),
        "overdue": overdue,
        "due_soon": due_soon
    }


@app.post("/webhook/reminder-due")
def n8n_reminder_webhook(db: Session = Depends(get_db)):
    """Webhook endpoint triggered by n8n Schedule + HTTP Request nodes."""
    today = datetime.now().strftime("%Y-%m-%d")
    tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")

    due_tasks = db.query(Task).filter(
        Task.status != "Done",
        Task.deadline.isnot(None),
        Task.deadline <= tomorrow
    ).all()

    alerts = [
        {
            "task_id": t.id,
            "title": t.title,
            "priority": t.priority,
            "deadline": t.deadline,
            "status": "OVERDUE" if t.deadline < today else "DUE_SOON",
            "assignee": t.assignee or "Needs confirmation"
        }
        for t in due_tasks
    ]

    return {
        "triggered_at": datetime.utcnow().isoformat(),
        "total_alerts": len(alerts),
        "alerts": alerts
    }


# --- RAG "ASK YOUR NOTES" ---
@app.post("/ask")
def ask_notes(
    payload: AskRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return answer_with_rag(current_user.id, payload.question, db)