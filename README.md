# TaskPilot AI
**Tagline:** *From scattered conversations to organized action.*

TaskPilot AI is a full-stack AI productivity platform that converts unstructured emails, chat messages, and meeting transcripts into structured summaries, Minutes of Meeting (MOM), and human-approved, deadline-tracked tasks.

---

## 1. Problem Statement & Objectives
Professionals and students receive action items scattered across emails, WhatsApp/Slack messages, and meeting notes. Manually tracking deadlines, owners, and priorities leads to missed deliverables.

**Objectives:**
- Extract actionable tasks, deadlines, owners, and priority levels (`Critical`, `High`, `Medium`, `Low`) using Google Gemini structured JSON outputs.
- Enforce **human-in-the-loop approval** (checkbox review + inline editing) before extracted tasks enter the database.
- Never hallucinate missing owners or dates—mark unknown fields explicitly as `Needs confirmation`.
- Provide an honest, clearly labelled **`DEMO MODE - not real AI`** fallback when no API key is configured.
- Enable semantic workspace Q&A via TF-IDF Retrieval-Augmented Generation (RAG), Model Context Protocol (MCP) tool exposure, and n8n webhook automation.

---

## 2. System Architecture

```mermaid
flowchart TD
    UI[Frontend SPA: HTML5 + Tailwind CSS + Vanilla JS + Chart.js] -->|REST JSON + JWT| API[FastAPI Backend]
    API --> AUTH[JWT Auth & RBAC: Admin / User]
    API --> DB[(SQLite + SQLAlchemy ORM)]
    API --> AI[Gemini 2.0 Flash Structured JSON / DEMO MODE Fallback]
    API --> RAG[TF-IDF Vectorizer + Cosine Similarity RAG]
    API --> DOCX[python-docx MOM Exporter]
    N8N[n8n Workflow Engine] -->|POST /webhook/reminder-due| API
    MCP[mcp_server.py - FastMCP Stdio] --> DB