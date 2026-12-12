import os
from typing import List, Dict
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.orm import Session
from dotenv import load_dotenv
from google import genai

from app.models import Document, Task

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
MODEL_NAME = "gemini-2.0-flash"


def retrieve_relevant_context(user_id: int, question: str, db: Session, top_k: int = 3) -> List[Dict]:
    docs = db.query(Document).filter(Document.user_id == user_id).all()
    tasks = db.query(Task).filter(Task.user_id == user_id).all()

    corpus = []
    metadata = []

    for d in docs:
        corpus.append(f"{d.title}: {d.content}")
        metadata.append({
            "source": f"Document ({d.source_type}): {d.title}",
            "snippet": (d.summary or d.content)[:220]
        })

    for t in tasks:
        corpus.append(f"Task: {t.title}. {t.description or ''}. Priority: {t.priority}. Deadline: {t.deadline}. Assignee: {t.assignee}")
        metadata.append({
            "source": f"Task #{t.id}: {t.title} (Ref: {t.source_ref or 'Manual'})",
            "snippet": f"Status: {t.status} | Priority: {t.priority} | Deadline: {t.deadline or 'Needs confirmation'} | Owner: {t.assignee or 'Needs confirmation'}"
        })

    if not corpus:
        return []

    vectorizer = TfidfVectorizer(stop_words="english")
    try:
        tfidf_matrix = vectorizer.fit_transform(corpus + [question])
        similarities = cosine_similarity(tfidf_matrix[-1], tfidf_matrix[:-1]).flatten()
    except ValueError:
        return metadata[:top_k]

    ranked_indices = similarities.argsort()[::-1]
    results = []
    for idx in ranked_indices[:top_k]:
        item = metadata[idx].copy()
        item["score"] = round(float(similarities[idx]), 3)
        results.append(item)
    return results


def answer_with_rag(user_id: int, question: str, db: Session) -> Dict:
    sources = retrieve_relevant_context(user_id, question, db, top_k=3)

    if not sources:
        return {
            "answer": "No processed emails, meeting notes, or tasks found in your workspace yet. Analyze a message in 'Smart Extract' first!",
            "sources": [],
            "ai_mode": "rag-empty"
        }

    context_block = "\n".join(
        [f"- [{s['source']}] {s['snippet']}" for s in sources]
    )

    if GEMINI_API_KEY and GEMINI_API_KEY != "your_google_gemini_api_key_here":
        try:
            client = genai.Client(api_key=GEMINI_API_KEY)
            prompt = f"""
            Answer the user's question strictly using the retrieved workspace context below.
            If the answer is not in the context, state that clearly without guessing.

            Retrieved Context:
            {context_block}

            Question: {question}
            """
            response = client.models.generate_content(
                model=MODEL_NAME,
                contents=prompt
            )
            return {
                "answer": response.text.strip(),
                "sources": sources,
                "ai_mode": "gemini-rag"
            }
        except Exception as e:
            print(f"[RAG Gemini Fallback] {e}")

    top = sources[0]
    return {
        "answer": f"DEMO MODE - not real AI (TF-IDF Match from {top['source']}): \"{top['snippet']}\"",
        "sources": sources,
        "ai_mode": "DEMO MODE - not real AI"
    }