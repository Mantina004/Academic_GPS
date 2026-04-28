"""
semantic_search.py
------------------
Builds and queries a ChromaDB vector store for AGPS.
Three collections:  courses | faculty | reviews

Usage:
    python semantic_search.py          # builds/rebuilds the index
    from semantic_search import ...    # import functions in app.py
"""

import json
import os
import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer

# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────
DATA_DIR    = os.path.join(os.path.dirname(__file__), "data")
CHROMA_DIR  = os.path.join(os.path.dirname(__file__), "chroma_store")
MODEL_NAME  = "all-MiniLM-L6-v2"

# ─────────────────────────────────────────────
# LAZY SINGLETONS  (loaded once on first import)
# ─────────────────────────────────────────────
_model  = None
_client = None

def _get_model():
    global _model
    if _model is None:
        print("[SemanticSearch] Loading embedding model …")
        _model = SentenceTransformer(MODEL_NAME)
    return _model

def _get_client():
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(path=CHROMA_DIR)
    return _client

# ─────────────────────────────────────────────
# INDEX BUILDER
# ─────────────────────────────────────────────
def build_index():
    model  = _get_model()
    client = _get_client()

    # ── COURSES ──────────────────────────────
    courses = json.load(open(os.path.join(DATA_DIR, "courses_new.json"), encoding="utf-8"))
    col_c = client.get_or_create_collection("courses")

    # Only add if not already indexed
    existing_ids = set(col_c.get()["ids"])
    new_courses = [c for c in courses if c["course_id"] not in existing_ids]

    if new_courses:
        docs_c = [
            f"{c['name']}. {c.get('description', '')} {c.get('syllabus', '')} Difficulty: {c.get('difficulty', '')}".strip()
            for c in new_courses
        ]
        metas_c = [
            {
                "course_id":   c["course_id"],
                "name":        c["name"],
                "difficulty":  c.get("difficulty", ""),
                "credits":     int(c.get("credits", 0)),
                "description": c.get("description", "")[:300],
            }
            for c in new_courses
        ]
        ids_c = [c["course_id"] for c in new_courses]
        embs_c = model.encode(docs_c, show_progress_bar=True).tolist()
        col_c.add(documents=docs_c, embeddings=embs_c, metadatas=metas_c, ids=ids_c)
        print(f"[SemanticSearch] Indexed {len(new_courses)} courses.")
    else:
        print("[SemanticSearch] Courses already indexed – skipping.")

    # ── FACULTY ──────────────────────────────
    faculty = json.load(open(os.path.join(DATA_DIR, "faculty_new.json"), encoding="utf-8"))
    col_f = client.get_or_create_collection("faculty")

    existing_f = set(col_f.get()["ids"])
    new_faculty = [f for f in faculty if f["faculty_id"] not in existing_f]

    if new_faculty:
        docs_f = [
            f"{f['name']}. {f.get('bio', '')} Teaching style: {f.get('teaching_style', '')} Expertise: {', '.join(f.get('expertise', []) if isinstance(f.get('expertise'), list) else [str(f.get('expertise', ''))])}"
            for f in new_faculty
        ]
        metas_f = [
            {
                "faculty_id":     f["faculty_id"],
                "name":           f["name"],
                "teaching_style": f.get("teaching_style", ""),
                "bio":            f.get("bio", "")[:300],
            }
            for f in new_faculty
        ]
        ids_f = [f["faculty_id"] for f in new_faculty]
        embs_f = model.encode(docs_f, show_progress_bar=True).tolist()
        col_f.add(documents=docs_f, embeddings=embs_f, metadatas=metas_f, ids=ids_f)
        print(f"[SemanticSearch] Indexed {len(new_faculty)} faculty.")
    else:
        print("[SemanticSearch] Faculty already indexed – skipping.")

    # ── REVIEWS ──────────────────────────────
    reviews = json.load(open(os.path.join(DATA_DIR, "reviews_new.json"), encoding="utf-8"))
    col_r = client.get_or_create_collection("reviews")

    existing_r = set(col_r.get()["ids"])
    new_reviews = [r for r in reviews if r["review_id"] not in existing_r]

    if new_reviews:
        docs_r = [
            f"Course review: {r.get('course_review', '')} Faculty review: {r.get('faculty_review', '')} Difficulty: {r.get('difficulty_feedback', '')}"
            for r in new_reviews
        ]
        metas_r = [
            {
                "review_id":      r["review_id"],
                "course_rating":  int(r.get("course_rating", 0)),
                "faculty_rating": int(r.get("faculty_rating", 0)),
            }
            for r in new_reviews
        ]
        ids_r = [r["review_id"] for r in new_reviews]
        embs_r = model.encode(docs_r, show_progress_bar=True).tolist()
        col_r.add(documents=docs_r, embeddings=embs_r, metadatas=metas_r, ids=ids_r)
        print(f"[SemanticSearch] Indexed {len(new_reviews)} reviews.")
    else:
        print("[SemanticSearch] Reviews already indexed – skipping.")

    print("[SemanticSearch] Index build complete ✅")


# ─────────────────────────────────────────────
# SEARCH FUNCTIONS
# ─────────────────────────────────────────────
def search_courses(query: str, n: int = 5) -> list[dict]:
    """Return top-n courses semantically similar to the query string."""
    model  = _get_model()
    client = _get_client()
    col    = client.get_or_create_collection("courses")

    emb = model.encode([query]).tolist()
    results = col.query(query_embeddings=emb, n_results=min(n, col.count()))

    out = []
    for i, meta in enumerate(results["metadatas"][0]):
        out.append({
            **meta,
            "score": round(1 - results["distances"][0][i], 4),   # cosine similarity
        })
    return out


def search_faculty(query: str, n: int = 5) -> list[dict]:
    """Return top-n faculty semantically matching the query."""
    model  = _get_model()
    client = _get_client()
    col    = client.get_or_create_collection("faculty")

    emb = model.encode([query]).tolist()
    results = col.query(query_embeddings=emb, n_results=min(n, col.count()))

    out = []
    for i, meta in enumerate(results["metadatas"][0]):
        out.append({
            **meta,
            "score": round(1 - results["distances"][0][i], 4),
        })
    return out


def search_reviews(query: str, n: int = 5) -> list[dict]:
    """Return top-n reviews semantically matching the query."""
    model  = _get_model()
    client = _get_client()
    col    = client.get_or_create_collection("reviews")

    emb = model.encode([query]).tolist()
    results = col.query(query_embeddings=emb, n_results=min(n, col.count()))

    out = []
    for i in range(len(results["metadatas"][0])):
        out.append({
            **results["metadatas"][0][i],
            "text":  results["documents"][0][i][:200],
            "score": round(1 - results["distances"][0][i], 4),
        })
    return out


def get_recommendations_for_student(interests: list[str], completed_course_names: list[str], n: int = 5) -> list[dict]:
    """
    Given a student's list of interest labels and completed course names,
    return top-n recommended courses they haven't taken yet,
    sorted by semantic similarity to their interests.
    """
    if not interests:
        # fallback: return top-rated courses
        return search_courses("highly rated interesting advanced course", n=n)

    # Build a rich query from all interests
    query = "Courses related to: " + ", ".join(interests)

    courses = search_courses(query, n=n * 3)   # fetch extra, then filter

    # Filter out already-completed courses (case-insensitive)
    completed_lower = {c.lower() for c in completed_course_names}
    filtered = [c for c in courses if c["name"].lower() not in completed_lower]

    return filtered[:n]


def get_rag_context(user_query: str) -> str:
    """
    Build a short context string of relevant courses, faculty, and reviews
    to inject into the LLM prompt before answering a query.
    """
    courses = search_courses(user_query, n=3)
    faculty = search_faculty(user_query, n=2)
    reviews = search_reviews(user_query, n=2)

    lines = ["[Relevant Context from University Database]"]

    if courses:
        lines.append("\nCourses:")
        for c in courses:
            lines.append(f"  - {c['name']} ({c['difficulty']}, {c['credits']} credits): {c['description'][:120]}...")

    if faculty:
        lines.append("\nFaculty:")
        for f in faculty:
            lines.append(f"  - {f['name']} | Style: {f['teaching_style']} | {f['bio'][:100]}...")

    if reviews:
        lines.append("\nStudent Reviews (sample):")
        for r in reviews:
            lines.append(f"  - Rating {r['course_rating']}/5: {r['text'][:120]}...")

    return "\n".join(lines)


# ─────────────────────────────────────────────
# STANDALONE TEST / INDEX BUILD
# ─────────────────────────────────────────────
if __name__ == "__main__":
    build_index()

    print("\n--- Course search: 'machine learning neural networks' ---")
    for r in search_courses("machine learning neural networks", n=5):
        print(f"  {r['name']} ({r['difficulty']}) | score={r['score']}")

    print("\n--- Faculty search: 'strict professor heavy assignments' ---")
    for r in search_faculty("strict professor heavy assignments", n=3):
        print(f"  {r['name']} | {r['teaching_style']} | score={r['score']}")

    print("\n--- Review search: 'easy course helpful professor' ---")
    for r in search_reviews("easy course helpful professor", n=3):
        print(f"  score={r['score']} | {r['text'][:80]}")
