from typing import List, Dict
from fastapi import HTTPException
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.orm import Session
from google import genai

from app.models import Document, Task
from app.ai_service import get_gemini_api_key, MODEL_NAME


def retrieve_relevant_context(user_id: int, question: str, db: Session, top_k: int = 4) -> List[Dict]:
    docs = db.query(Document).filter(Document.user_id == user_id).all()
    tasks = db.query(Task).filter(Task.user_id == user_id).all()

    corpus = []
    metadata = []

    for d in docs:
        corpus.append(f"{d.title}: {d.content}")
        metadata.append({
            "source": f"Document ({d.source_type}): {d.title}",
            "snippet": (d.content or d.summary or "")[:700]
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
    sources = retrieve_relevant_context(user_id, question, db, top_k=4)

    if not sources:
        return {
            "answer": "No processed emails, meeting notes, or tasks found in your workspace yet. Analyze a message first!",
            "sources": [],
            "ai_mode": "rag-empty"
        }

    context_block = "\n".join(
        [f"- [{s['source']}] {s['snippet']}" for s in sources]
    )

    api_key = get_gemini_api_key()

    if api_key:
        try:
            client = genai.Client(api_key=api_key)
            prompt = f"""
            Answer the user's question strictly using the retrieved workspace context below.
            If the answer is not in the context, say so clearly without guessing.
            Never invent owners or deadlines. Keep the answer short and well organised.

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
            raise HTTPException(
                status_code=502,
                detail=f"Gemini API Error ({MODEL_NAME}): {str(e)}"
            )

    # Demo mode runs ONLY when no GEMINI_API_KEY is set
    top = sources[0]
    return {
        "answer": f"DEMO MODE - not real AI (TF-IDF match from {top['source']}): \"{top['snippet'][:220]}\"",
        "sources": sources,
        "ai_mode": "DEMO MODE - not real AI"
    }