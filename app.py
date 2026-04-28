import os
os.environ["USE_TF"] = "0"
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from cypher_generator import generate_cypher, classify_intent
from main import run_query
from fastapi.responses import HTMLResponse
from fastapi import Request
from main import run_cypher, generate_answer
from cypher_generator import generate_cypher, validate_cypher, classify_intent
from fastapi.staticfiles import StaticFiles
import os

# Semantic search (lazy-loaded on first request)
SEMANTIC_ERROR = None
try:
    from semantic_search import get_recommendations_for_student, get_rag_context, build_index
    import threading
    # Run build in background to avoid blocking server start
    threading.Thread(target=build_index, daemon=True).start()   
    SEMANTIC_ENABLED = True
    print("[Success] Semantic Search module loaded.")
except Exception as _se:
    SEMANTIC_ERROR = str(_se)
    print(f"[Warning] Semantic search not available: {SEMANTIC_ERROR}")
    SEMANTIC_ENABLED = False

app = FastAPI()

import os
conversation_history = {}
app.mount("/static", StaticFiles(directory="static"), name="static")

# Allow frontend connection
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatInput(BaseModel):
    message: str
    student_id: str

class LoginInput(BaseModel):
    student_id: str
    password: str


# CHAT ENDPOINT
@app.post("/chat")
def chat(data: ChatInput):
    user_query = data.message
    student_id = data.student_id 

    try:
        # Initialize history for this student
        if student_id not in conversation_history:
            conversation_history[student_id] = []

        # Get this student's history
        history = conversation_history[student_id]

        # Add user message to history
        history.append({"role": "user", "content": user_query})

        # Step 1: Context-aware intent classification
        intent = classify_intent(user_query, history[:-1])  # history without the current message

        # GREETING
        if intent == "GREETING":
            reply = "Hello! 👋 Ask me about courses, students, or faculty."

        # KNOWLEDGE GRAPH QUERY
        elif intent == "KNOWLEDGE_GRAPH_QUERY":

            # Step 2: Generate Cypher (with history)
            cypher_query = generate_cypher(user_query, history, student_id)

            # Step 2b: Inject semantic RAG context (if available)
            rag_context = ""
            if SEMANTIC_ENABLED:
                try:
                    # Only include faculty context if the user asks about them
                    faculty_keywords = ["faculty", "professor", "prof", "teach", "style", "behavior", "strict", "lenient"]
                    include_faculty = any(kw in user_query.lower() for kw in faculty_keywords)
                    
                    rag_context = get_rag_context(user_query) # We still get context, but the LLM in main.py filters it better now.
                except Exception:
                    pass

            # Step 3: Validate (Security & Privacy Check)
            import re
            id_pattern = r'VU\d{2}CSEN\d{7}'
            all_ids_in_query = re.findall(id_pattern, cypher_query.upper())
            
            # Privacy: Check for IDOR (Insecure Direct Object Reference)
            is_unauthorized = any(found_id != student_id.upper() for found_id in all_ids_in_query)

            if not validate_cypher(cypher_query):
                reply = "I couldn't safely process that request."
            elif is_unauthorized or "ACCESS_DENIED" in cypher_query:
                reply = "Sorry, I can't access data for other students due to privacy protections. 🛡️"
            else:
                try:
                    # Step 4: Run query
                    results = run_cypher(cypher_query)
                    # Step 5: Generate smart answer (with semantic context)
                    reply = generate_answer(user_query, cypher_query, results, rag_context=rag_context)
                except Exception as query_err:
                    err_msg = str(query_err)
                    if "TypeError" in err_msg or "type error" in err_msg.lower():
                        reply = "I had trouble computing that — there might be a mismatch in my query (like averaging text data). Could you rephrase your question? ✨"
                    else:
                        reply = f"I ran into a database issue for that query. Try asking in a slightly different way!"

        # OTHER
        else:
            reply = "I can help with university data like courses, faculty, and students."

        # Save assistant reply
        history.append({"role": "assistant", "content": reply})

        return {"reply": reply}

    except Exception as e:
        return {"reply": f"Error: {str(e)}"}

# HISTORY ENDPOINT
@app.get("/chat-history/{student_id}")
def get_chat_history(student_id: str):
    if student_id not in conversation_history:
        return {"history": []}
    return {"history": conversation_history[student_id]}

# LOGIN ENDPOINT
@app.post("/login")
def login(data: LoginInput):
    student_id = data.student_id
    password = data.password

    # 🔥 TEMP HARDCODED USERS (for now)
    users = {
        "VU23CSEN0300101": {"password": "password@1", "name": "Aarav"},
        "VU24CSEN0200234": {"password": "password@2", "name": "Ishita"},
        "VU22CSEN0500456": {"password": "password@3", "name": "Rahul"},
        "VU22CSEN0400789": {"password": "password@4", "name": "Mehul"},
        "VU22CSEN0201208": {"password": "password@5", "name": "Kiran"},
        "VU22CSEN0401203": {"password": "password@6", "name": "Sanjay"}
    }

    if student_id in users and users[student_id]["password"] == password:
        return {
            "message": "Login successful",
            "student_id": student_id,
            "name": users[student_id]["name"] 
        }

    raise HTTPException(status_code=401, detail="Invalid credentials")

# 🔹 SIDEBAR DATA
@app.get("/get_sidebar_info")
def get_sidebar_info():
    try:
        courses_query = "MATCH (c:Course) RETURN c.name AS name LIMIT 10"
        faculty_query = "MATCH (f:Faculty) RETURN f.name AS name LIMIT 10"

        courses = [r["name"] for r in run_query(courses_query)]
        faculty = [r["name"] for r in run_query(faculty_query)]

        return {
            "courses": courses,
            "faculty": faculty
        }

    except Exception as e:
        return {"courses": [], "faculty": []}

@app.get("/")
def serve_ui():
    return FileResponse(os.path.join("templates", "login.html"))


@app.get("/chat-ui")
def serve_chat():
    return FileResponse(os.path.join("templates", "index.html"))

@app.get("/dashboard")
def serve_dashboard():
    return FileResponse(os.path.join("templates", "dashboard.html"))

def grade_to_points(grade):
    mapping = {
        "O": 10,
        "A": 9,
        "B": 8,
        "C": 7,
        "D": 6,
        "P": 5,
        "F": 0
    }
    return mapping.get(grade, 0)

@app.get("/student-dashboard/{student_id}")
def get_dashboard(student_id: str):

    # 🔹 Get student info
    student_query = f"""
    MATCH (s:Student {{student_id: '{student_id}'}})
    RETURN s.current_semester AS semester, s.name AS name
    """
    student = run_cypher(student_query)

    # 🔹 Courses + grades
    course_query = f"""
    MATCH (s:Student {{student_id: '{student_id}'}})
          -[r:COMPLETED]->(c:Course)
    RETURN c.name AS course, r.grade AS grade
    """
    courses = run_cypher(course_query)

    interest_query = f"""
    MATCH (s:Student {{student_id: '{student_id}'}})
          -[:INTERESTED_IN]->(d)
    RETURN DISTINCT d.name AS interest
    """
    raw_interests = run_cypher(interest_query)
    # Filter out messy data like "Unit 4..." or "Module 1..."
    interests = [i for i in raw_interests if i["interest"] and not any(i["interest"].lower().startswith(p) for p in ["unit ", "module "])]

    # 🔥 Compute CGPA
    total = 0
    count = 0

    for c in courses:
        if c["grade"]:
            total += grade_to_points(c["grade"])
            count += 1

    cgpa = round(total / count, 2) if count > 0 else "-"

    # 🔥 Credits (temporary logic)
    credits = len(courses) * 3 if courses else 0

    # 🔹 Top Skills (Frequency-based)
    skills_query = f"""
    MATCH (s:Student {{student_id: '{student_id}'}})-[:COMPLETED]->(c:Course)-[:TEACHES]->(sk:Skill)
    RETURN sk.name AS skill, count(sk) AS count
    ORDER BY count DESC
    """
    skills = run_cypher(skills_query)

    return {
        "overview": {
            "credits": credits,
            "cgpa": cgpa,
            "semester": student[0]["semester"] if student else "-"
        },
        "courses": courses,
        "interests": interests,
        "skills": skills
    }

# 🔹 RECOMMENDATIONS ENDPOINT
@app.get("/recommendations/{student_id}")
def get_recommendations(student_id: str):
    if not SEMANTIC_ENABLED:
        return {"recommendations": []}

    try:
        # Get interests from Neo4j
        interest_q = f"MATCH (s:Student {{student_id: '{student_id}'}})-[:INTERESTED_IN]->(d) RETURN DISTINCT d.name AS interest"
        raw_ints = [r["interest"] for r in run_cypher(interest_q) if r["interest"]]
        # Clean interests
        interests = [i for i in raw_ints if not any(i.lower().startswith(p) for p in ["unit ", "module "])]

        # Get completed course names
        completed_q = f"MATCH (s:Student {{student_id: '{student_id}'}})-[:COMPLETED]->(c:Course) RETURN c.name AS name"
        completed = [r["name"] for r in run_cypher(completed_q)]

        # Semantic recommendations
        recs = get_recommendations_for_student(interests, completed, n=5)
        return {"recommendations": recs, "based_on": interests}

    except Exception as e:
        return {"recommendations": [], "error": str(e)}


@app.get("/debug/semantic")
def debug_semantic():
    return {
        "enabled": SEMANTIC_ENABLED,
        "error": SEMANTIC_ERROR,
        "chroma_dir_exists": os.path.exists("chroma_store")
    }

# 🔹 FORMAT OUTPUT
def format_results(results):
    output = ""
    for r in results:
        for key, value in r.items():
            clean_key = key.split('.')[-1]
            output += f"• {value}\n"
    return output