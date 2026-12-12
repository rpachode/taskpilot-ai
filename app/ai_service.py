import os
import json
import re
from pathlib import Path
from datetime import datetime, timedelta
from dotenv import load_dotenv
from fastapi import HTTPException
from google import genai
from google.genai import types

from app.schemas import (
    UnifiedAnalysisResponse,
    ExtractionResponse,
    SummaryResponse,
    MOMResponse,
)

# Load .env from the project root, even if uvicorn is started from another folder
ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH, override=True)

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

VALID_PRIORITIES = ["Critical", "High", "Medium", "Low"]


def get_gemini_api_key() -> str:
    load_dotenv(dotenv_path=ENV_PATH, override=True)
    raw = os.getenv("GEMINI_API_KEY", "").strip().strip('"').strip("'")
    if not raw or raw == "your_google_gemini_api_key_here":
        return ""
    return raw


def is_real_gemini_enabled() -> bool:
    return bool(get_gemini_api_key())


def _get_client():
    key = get_gemini_api_key()
    if not key:
        return None
    return genai.Client(api_key=key)


def _raise_gemini_http_error(err: Exception):
    raise HTTPException(
        status_code=502,
        detail=f"Gemini API Error ({MODEL_NAME}): {str(err)}"
    )


def _clean_json_text(raw: str) -> str:
    """Remove ```json fences if Gemini adds them."""
    text = (raw or "").strip()
    text = re.sub(r"^```(?:json)?", "", text).strip()
    text = re.sub(r"```$", "", text).strip()
    return text


def _normalize_data(data: dict, source_label: str) -> dict:
    """Fill missing keys so Pydantic validation never fails on small gaps."""
    data.setdefault("detected_type", "email")
    data.setdefault("summary", "")
    data["key_info"] = data.get("key_info") or []
    data["tasks"] = data.get("tasks") or []
    data["is_meeting"] = bool(data.get("is_meeting", False))

    for t in data["tasks"]:
        if t.get("priority") not in VALID_PRIORITIES:
            t["priority"] = "Medium"
        t["description"] = t.get("description") or ""
        t["category"] = t.get("category") or "General"

    mom = data.get("mom")
    if mom:
        mom["attendees"] = mom.get("attendees") or []
        mom["decisions"] = mom.get("decisions") or []
        mom["action_items"] = mom.get("action_items") or []
        mom["agenda"] = mom.get("agenda") or ""
        mom["discussion_summary"] = mom.get("discussion_summary") or ""
        mom["meeting_title"] = mom.get("meeting_title") or source_label
        data["mom"] = mom
    else:
        data["mom"] = None
        if data["is_meeting"]:
            data["is_meeting"] = False

    data["source_ref"] = source_label
    data["ai_mode"] = "gemini"
    data["model_used"] = MODEL_NAME
    return data


def analyze_unified_inbox(text: str, title_hint: str = "") -> UnifiedAnalysisResponse:
    """
    Smart Inbox pipeline:
    1. Detects the content type automatically
    2. Summarizes it
    3. Extracts tasks (never invents deadlines or owners; uses null)
    4. Generates a MOM if it is a meeting
    If a key is set and Gemini fails, the exact error is shown (no silent demo fallback).
    Demo mode only runs when no key is configured.
    """
    client = _get_client()
    today_str = datetime.now().strftime("%Y-%m-%d")
    source_label = title_hint.strip() or f"Inbox Note ({today_str})"

    if client:
        prompt = f"""
You are TaskPilot AI, an expert executive productivity assistant.
Today's date is {today_str}.

Analyze the incoming text and perform ALL four steps:
(a) Detect the exact communication type in detected_type: one of "email", "whatsapp_chat", "message", or "meeting_transcript".
(b) Write a clear 2-3 sentence summary and 3-5 key_info highlights.
(c) Extract all actionable tasks:
    - title: clear action phrase
    - description: concise context
    - priority: strictly one of "Critical", "High", "Medium", or "Low"
    - category: one of "Work", "Meeting", "Engineering", "Study", or "General"
    - deadline: strictly YYYY-MM-DD ONLY if explicitly mentioned or clearly inferable relative to today; otherwise null. NEVER invent a deadline.
    - assignee: person's name ONLY if explicitly mentioned; otherwise null. NEVER invent an owner.
    - missing_info: if deadline or owner is missing or ambiguous write "Needs confirmation" (for example "Owner and deadline need confirmation"); otherwise null.
(d) If the text is a meeting transcript or meeting notes, set is_meeting to true and fill mom. Otherwise set is_meeting to false and mom to null.

Return ONLY valid JSON with exactly these keys: detected_type, summary, key_info (list of strings), tasks (list of objects with keys: title, description, priority, category, deadline, assignee, missing_info), is_meeting (true or false), mom (null, or an object with keys: meeting_title, meeting_date, attendees (list of strings), agenda, discussion_summary, decisions (list of strings), action_items (list of objects with keys: task, owner, deadline)). Use null for any unknown value.

Source Reference Title: "{source_label}"
Incoming Text:
\"\"\"{text}\"\"\"
"""
        try:
            response = client.models.generate_content(
                model=MODEL_NAME,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.1,
                ),
            )
            data = json.loads(_clean_json_text(response.text))
            data = _normalize_data(data, source_label)
            return UnifiedAnalysisResponse(**data)
        except Exception as e:
            _raise_gemini_http_error(e)

    # --- DEMO MODE (runs ONLY when GEMINI_API_KEY is not set) ---
    lower = text.lower()
    is_meeting = any(k in lower for k in ["attendees:", "agenda:", "minutes", "meeting", "transcript", "decisions:"])
    is_whatsapp = any(k in lower for k in ["[", "pm]", "am]", "whatsapp", "hey guys", "bro"])
    detected = "meeting_transcript" if is_meeting else ("whatsapp_chat" if is_whatsapp else "email")
    tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
    preview = text.strip().splitlines()[0][:75] if text.strip() else "Incoming message"

    mom_block = None
    if is_meeting:
        mom_block = {
            "meeting_title": source_label,
            "meeting_date": today_str,
            "attendees": ["Needs confirmation"],
            "agenda": "Review deliverables, align on responsibilities, and confirm deadlines.",
            "discussion_summary": f"DEMO MODE - not real AI: Meeting notes analyzed ('{preview}...').",
            "decisions": ["Require human confirmation before adding extracted tasks to the board."],
            "action_items": [
                {"task": "Complete reviewed action items", "owner": None, "deadline": None}
            ],
        }

    return UnifiedAnalysisResponse(
        detected_type=detected,
        summary=f"DEMO MODE - not real AI: Auto-detected {detected.replace('_', ' ')} ('{preview}...'). Add GEMINI_API_KEY in .env for live Gemini analysis.",
        key_info=[
            "DEMO MODE - not real AI (GEMINI_API_KEY is empty in .env)",
            f"Auto-classified source format: {detected}",
            "Unknown deadlines and owners are left null (Needs confirmation)",
        ],
        tasks=[
            {
                "title": "Review and finalize primary deliverable from thread",
                "description": f"Source: {preview}",
                "priority": "Critical",
                "category": "Work",
                "deadline": tomorrow,
                "assignee": None,
                "missing_info": "Owner not specified - Needs confirmation",
            },
            {
                "title": "Confirm pending timeline and stakeholder sign-off",
                "description": "Follow up on unconfirmed details in message",
                "priority": "Medium",
                "category": "General",
                "deadline": None,
                "assignee": None,
                "missing_info": "Deadline and owner missing - Needs confirmation",
            },
        ],
        is_meeting=is_meeting,
        mom=mom_block,
        source_ref=source_label,
        ai_mode="DEMO MODE - not real AI",
        model_used="demo-fallback",
    )


def analyze_and_extract(text: str, source_type: str = "email") -> ExtractionResponse:
    unified = analyze_unified_inbox(text, title_hint=source_type)
    return ExtractionResponse(
        summary=unified.summary,
        key_info=unified.key_info,
        tasks=unified.tasks,
        ai_mode=unified.ai_mode,
    )


def summarize_text(text: str, source_type: str = "email") -> SummaryResponse:
    unified = analyze_unified_inbox(text, title_hint=source_type)
    return SummaryResponse(
        summary=unified.summary,
        bullet_points=unified.key_info,
        sentiment="Action Required",
        ai_mode=unified.ai_mode,
    )


def generate_mom(transcript: str, title_hint: str = "Project Sync Meeting") -> MOMResponse:
    unified = analyze_unified_inbox(transcript, title_hint=title_hint)
    if unified.mom:
        return MOMResponse(
            meeting_title=unified.mom.meeting_title,
            meeting_date=unified.mom.meeting_date,
            attendees=unified.mom.attendees,
            agenda=unified.mom.agenda,
            discussion_summary=unified.mom.discussion_summary,
            decisions=unified.mom.decisions,
            action_items=unified.mom.action_items,
            ai_mode=unified.ai_mode,
        )
    return MOMResponse(
        meeting_title=title_hint,
        meeting_date=None,
        attendees=["Needs confirmation"],
        agenda="Review discussion points and action items.",
        discussion_summary=unified.summary,
        decisions=unified.key_info,
        action_items=[
            {"task": t.title, "owner": t.assignee, "deadline": t.deadline}
            for t in unified.tasks
        ],
        ai_mode=unified.ai_mode,
    )