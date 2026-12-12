import os
import pytest
from datetime import datetime, timedelta
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Force DEMO MODE during automated tests so no external API key is needed
os.environ["GEMINI_API_KEY"] = ""

from app.database import Base, get_db
from app.main import app

TEST_DB_URL = "sqlite:///./test_taskpilot.db"
engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(scope="module", autouse=True)
def setup_test_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    if os.path.exists("test_taskpilot.db"):
        os.remove("test_taskpilot.db")


client = TestClient(app)


def test_01_health_check():
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["app"] == "TaskPilot AI"


def test_02_register_first_user_becomes_admin():
    res = client.post("/auth/register", json={
        "name": "Admin User",
        "email": "admin@taskpilot.ai",
        "password": "password123"
    })
    assert res.status_code == 201
    data = res.json()
    assert data["user"]["role"] == "admin"
    assert "access_token" in data


def test_03_register_second_user_becomes_regular_user():
    res = client.post("/auth/register", json={
        "name": "Standard User",
        "email": "user@taskpilot.ai",
        "password": "password123"
    })
    assert res.status_code == 201
    assert res.json()["user"]["role"] == "user"


def test_04_login_success_and_invalid_credentials():
    ok = client.post("/auth/login", json={
        "email": "admin@taskpilot.ai",
        "password": "password123"
    })
    assert ok.status_code == 200
    assert "access_token" in ok.json()

    bad = client.post("/auth/login", json={
        "email": "admin@taskpilot.ai",
        "password": "wrongpassword"
    })
    assert bad.status_code == 401


def test_05_role_based_access_control_admin_users():
    admin_token = client.post("/auth/login", json={
        "email": "admin@taskpilot.ai",
        "password": "password123"
    }).json()["access_token"]

    user_token = client.post("/auth/login", json={
        "email": "user@taskpilot.ai",
        "password": "password123"
    }).json()["access_token"]

    # Regular user must be blocked (403)
    forbidden = client.get("/admin/users", headers={"Authorization": f"Bearer {user_token}"})
    assert forbidden.status_code == 403

    # Admin user must succeed (200)
    allowed = client.get("/admin/users", headers={"Authorization": f"Bearer {admin_token}"})
    assert allowed.status_code == 200
    assert len(allowed.json()) == 2


def test_06_extract_tasks_demo_mode_and_no_invented_owners():
    token = client.post("/auth/login", json={
        "email": "admin@taskpilot.ai",
        "password": "password123"
    }).json()["access_token"]

    res = client.post(
        "/extract",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "text": "Please finalize the architecture document and follow up on sign-off.",
            "source_type": "email",
            "title": "Architecture Review Email"
        }
    )
    assert res.status_code == 200
    body = res.json()
    assert body["ai_mode"] == "DEMO MODE - not real AI"
    assert len(body["tasks"]) >= 1
    # Verify unknown owner is None (never invented)
    assert body["tasks"][0]["assignee"] is None


def test_07_tasks_crud_and_critical_priority():
    token = client.post("/auth/login", json={
        "email": "admin@taskpilot.ai",
        "password": "password123"
    }).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Create Critical task with source_ref
    created = client.post("/tasks", headers=headers, json={
        "title": "Deploy FastAPI security patch",
        "priority": "Critical",
        "status": "To Do",
        "deadline": "2026-12-20",
        "source_ref": "Security Audit Email"
    })
    assert created.status_code == 201
    task_id = created.json()["id"]
    assert created.json()["priority"] == "Critical"
    assert created.json()["source_ref"] == "Security Audit Email"

    # Read & filter
    listed = client.get("/tasks?priority=Critical", headers=headers)
    assert listed.status_code == 200
    assert any(t["id"] == task_id for t in listed.json())

    # Update status to Done
    updated = client.put(f"/tasks/{task_id}", headers=headers, json={"status": "Done"})
    assert updated.status_code == 200
    assert updated.json()["status"] == "Done"

    # Delete
    deleted = client.delete(f"/tasks/{task_id}", headers=headers)
    assert deleted.status_code == 204


def test_08_reminders_overdue_and_due_soon():
    token = client.post("/auth/login", json={
        "email": "admin@taskpilot.ai",
        "password": "password123"
    }).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    client.post("/tasks", headers=headers, json={
        "title": "Overdue compliance report",
        "priority": "High",
        "status": "To Do",
        "deadline": yesterday
    })

    rem = client.get("/reminders", headers=headers)
    assert rem.status_code == 200
    assert rem.json()["count"] >= 1
    assert any(item["title"] == "Overdue compliance report" for item in rem.json()["overdue"])


def test_09_n8n_webhook_reminder_due():
    res = client.post("/webhook/reminder-due")
    assert res.status_code == 200
    data = res.json()
    assert "total_alerts" in data
    assert data["total_alerts"] >= 1


def test_10_summarize_and_mom_generation():
    token = client.post("/auth/login", json={
        "email": "admin@taskpilot.ai",
        "password": "password123"
    }).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    sum_res = client.post("/summarize", headers=headers, json={
        "text": "Team sync discussed API endpoints, database migrations, and final QA deadlines.",
        "source_type": "email"
    })
    assert sum_res.status_code == 200
    assert "DEMO MODE" in sum_res.json()["ai_mode"]

    mom_res = client.post("/mom", headers=headers, json={
        "text": "Discussed FastAPI deployment on Render and decided to add Pytest CI.",
        "title": "Deployment Sync"
    })
    assert mom_res.status_code == 200
    mom_id = mom_res.json()["id"]

    # Verify DOCX export returns valid binary stream
    export_res = client.get(f"/mom/{mom_id}/export", headers=headers)
    assert export_res.status_code == 200
    assert "wordprocessingml" in export_res.headers["content-type"]


def test_11_rag_ask_notes():
    token = client.post("/auth/login", json={
        "email": "admin@taskpilot.ai",
        "password": "password123"
    }).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    ask_res = client.post("/ask", headers=headers, json={
        "question": "What did we discuss about FastAPI deployment?"
    })
    assert ask_res.status_code == 200
    assert len(ask_res.json()["sources"]) >= 1


def test_12_dashboard_stats_reflect_real_db():
    token = client.post("/auth/login", json={
        "email": "admin@taskpilot.ai",
        "password": "password123"
    }).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    stats = client.get("/dashboard/stats", headers=headers).json()
    assert stats["total"] >= 1
    assert stats["overdue"] >= 1
    assert stats["docs_processed"] >= 3