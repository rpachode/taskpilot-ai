"""
TaskPilot AI - Model Context Protocol (MCP) Server
Exposes task-management tools (`get_tasks`, `add_task`) over stdio using the official `mcp` Python SDK.
"""
from mcp.server.fastmcp import FastMCP
from app.database import SessionLocal, engine, Base
from app.models import Task, User

Base.metadata.create_all(bind=engine)

mcp = FastMCP("TaskPilot-AI-MCP")


@mcp.tool()
def get_tasks(status: str = "") -> list[dict]:
    """Retrieve tasks from TaskPilot AI SQLite database, optionally filtered by status ('To Do', 'In Progress', 'Done')."""
    db = SessionLocal()
    try:
        query = db.query(Task)
        if status:
            query = query.filter(Task.status == status)
        tasks = query.all()
        return [
            {
                "id": t.id,
                "title": t.title,
                "priority": t.priority,
                "status": t.status,
                "deadline": t.deadline,
                "assignee": t.assignee,
                "source_ref": t.source_ref,
            }
            for t in tasks
        ]
    finally:
        db.close()


@mcp.tool()
def add_task(title: str, priority: str = "Medium", deadline: str = "", assignee: str = "") -> dict:
    """Create a new task in TaskPilot AI database."""
    db = SessionLocal()
    try:
        first_user = db.query(User).first()
        user_id = first_user.id if first_user else 1
        valid_priorities = ["Critical", "High", "Medium", "Low"]
        task = Task(
            user_id=user_id,
            title=title,
            priority=priority if priority in valid_priorities else "Medium",
            status="To Do",
            deadline=deadline or None,
            assignee=assignee or None,
            source_ref="MCP Tool Call"
        )
        db.add(task)
        db.commit()
        db.refresh(task)
        return {"id": task.id, "title": task.title, "status": task.status, "message": "Task created via MCP"}
    finally:
        db.close()


if __name__ == "__main__":
    mcp.run()