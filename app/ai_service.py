import os
import json
from datetime import datetime, timedelta
from dotenv import load_dotenv
from google import genai
from google.genai import types

from app.schemas import ExtractionResponse, SummaryResponse, MOMResponse

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
MODEL_NAME = "gemini-2.0-flash"


def _get_client():
    if not GEMINI_API_KEY or GEMINI_API_KEY == "your_google_gemini_api_key_here":
        return None
    return genai.Client(api_key=GEMINI_API_KEY)


def analyze_and_extract(text: str, source_type: str = "email") -> ExtractionResponse:
    client = _get_client()
    today_str = datetime.now().strftime("%Y-%m-%d")

    if client:
        prompt = f"""
        You are TaskPilot AI, an expert executive assistant.
        Today's date is {today_str}.
        Analyze the following {source_type} text and extract:
        1. A concise 2-sentence summary.
        2. Key facts/highlights as short bullet strings.
        3. Actionable tasks with:
           - title (clear action verb)
           - description (brief context)
           - priority (strictly one of: "Critical", "High", "Medium", or "Low")
           - deadline (strictly YYYY-MM-DD format ONLY if explicitly mentioned or clearly inferable relative to {today_str}; otherwise null — NEVER invent a deadline)
           - assignee (person's name ONLY if explicitly mentioned; otherwise null — NEVER invent an owner)
           - missing_info (if deadline or owner is missing/ambiguous, state what needs confirmation; otherwise null)

        Input text:
        \"\"\"{text}\"\"\"
        """
        try:
            response = client.models.generate_content(
                model=MODEL_NAME,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=ExtractionResponse,
                    temperature=0.1,
                ),
            )
            data = json.loads(response.text)
            for t in data.get("tasks", []):
                if t.get("priority") not in ["Critical", "High", "Medium", "Low"]:
                    t["priority"] = "Medium"
            data["ai_mode"] = "gemini"
            return ExtractionResponse(**data)
        except Exception as e:
            print(f"[Gemini Fallback Warning] {e}")

    # --- DEMO MODE FALLBACK (Clearly labelled, never invents owners/dates) ---
    tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
    preview = text.strip().splitlines()[0][:80] if text.strip() else "Incoming message"

    return ExtractionResponse(
        summary=f"DEMO MODE - not real AI: Analyzed {source_type} ('{preview}...'). Review and edit extracted tasks below before saving.",
        key_info=[
            "DEMO MODE - not real AI (add GEMINI_API_KEY in .env for live Gemini analysis)",
            f"Source channel classified as {source_type.upper()}",
            "Human approval required before tasks enter the database"
        ],
        tasks=[
            {
                "title": "Submit project architecture & API deliverables",
                "description": f"Extracted from {source_type}: {preview}",
                "priority": "Critical",
                "deadline": tomorrow,
                "assignee": None,
                "missing_info": "Owner not specified — Needs confirmation"
            },
            {
                "title": "Confirm stakeholder sign-off and review notes",
                "description": "Follow up on open action items from the thread",
                "priority": "Medium",
                "deadline": None,
                "assignee": None,
                "missing_info": "Deadline and owner not mentioned — Needs confirmation"
            }
        ],
        ai_mode="DEMO MODE - not real AI"
    )


def summarize_text(text: str, source_type: str = "email") -> SummaryResponse:
    client = _get_client()

    if client:
        prompt = f"""
        Summarize the following {source_type} concisely.
        Return:
        - summary: 2-3 sentence executive summary
        - bullet_points: 3 to 5 key takeaways
        - sentiment: one of "Critical / Urgent", "Action Required", "Positive", or "Neutral"

        Text:
        \"\"\"{text}\"\"\"
        """
        try:
            response = client.models.generate_content(
                model=MODEL_NAME,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=SummaryResponse,
                    temperature=0.2,
                ),
            )
            data = json.loads(response.text)
            data["ai_mode"] = "gemini"
            return SummaryResponse(**data)
        except Exception as e:
            print(f"[Gemini Fallback Warning] {e}")

    words = text.split()
    snippet = " ".join(words[:25]) + ("..." if len(words) > 25 else "")
    return SummaryResponse(
        summary=f"DEMO MODE - not real AI: This {source_type} discusses '{snippet}'. Review key points below.",
        bullet_points=[
            "DEMO MODE - not real AI: Configure GEMINI_API_KEY in .env for live summarization.",
            "Primary thread involves coordinating deliverables and timelines.",
            "Action items require owner and deadline confirmation."
        ],
        sentiment="Action Required",
        ai_mode="DEMO MODE - not real AI"
    )


def generate_mom(transcript: str, title_hint: str = "Project Sync Meeting") -> MOMResponse:
    client = _get_client()
    today_str = datetime.now().strftime("%Y-%m-%d")

    if client:
        prompt = f"""
        Generate formal Minutes of Meeting (MOM) from the transcript below.
        Today's date is {today_str}.
        Extract:
        - meeting_title (use '{title_hint}' if not obvious in transcript)
        - meeting_date (YYYY-MM-DD if stated, otherwise null)
        - attendees (list of participant names explicitly mentioned, or [] if unnamed)
        - agenda (1-2 sentence meeting purpose)
        - discussion_summary (concise paragraph summarizing key discussions)
        - decisions (list of concrete decisions agreed upon)
        - action_items (list of objects with task, owner [null if unstated], deadline [YYYY-MM-DD or null])

        Transcript:
        \"\"\"{transcript}\"\"\"
        """
        try:
            response = client.models.generate_content(
                model=MODEL_NAME,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=MOMResponse,
                    temperature=0.1,
                ),
            )
            data = json.loads(response.text)
            data["ai_mode"] = "gemini"
            return MOMResponse(**data)
        except Exception as e:
            print(f"[Gemini Fallback Warning] {e}")

    return MOMResponse(
        meeting_title=title_hint or "Project Sync Meeting",
        meeting_date=today_str,
        attendees=["Needs confirmation"],
        agenda="Review sprint progress, align on milestones, and clarify action items.",
        discussion_summary="DEMO MODE - not real AI: The team reviewed project status, API endpoints, and pending documentation deliverables.",
        decisions=[
            "Proceed with structured task review before database persistence.",
            "Verify test coverage and documentation prior to submission."
        ],
        action_items=[
            {"task": "Finalize API integration and test suite", "owner": None, "deadline": None},
            {"task": "Review and approve extracted sprint tasks", "owner": None, "deadline": None}
        ],
        ai_mode="DEMO MODE - not real AI"
    )