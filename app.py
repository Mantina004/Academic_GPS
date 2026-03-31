from fastapi import FastAPI
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from cypher_generator import generate_cypher, classify_intent
from main import run_query   # or wherever your query function is
from fastapi.responses import HTMLResponse
from fastapi import Request
from main import run_cypher, generate_answer
from cypher_generator import generate_cypher, validate_cypher, classify_intent
from fastapi.staticfiles import StaticFiles 

app = FastAPI()

import os
conversation_history = []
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

# 🔹 CHAT ENDPOINT
@app.post("/chat")
def chat(data: ChatInput):
    user_query = data.message
    student_id = data.student_id 
    try:
        # 🔥 Add to history
        conversation_history.append({"role": "user", "content": user_query})

        # 🔥 Step 1: Intent classification (WITH context)
        context = " ".join([msg["content"] for msg in conversation_history[-3:]])
        intent = classify_intent(context)

        # 🟢 GREETING
        if intent == "GREETING":
            reply = "Hello! 👋 Ask me about courses, students, or faculty."

        # 🔵 KNOWLEDGE GRAPH QUERY
        elif intent == "KNOWLEDGE_GRAPH_QUERY":

            # Step 2: Generate Cypher (with history)
            cypher_query = generate_cypher(user_query, conversation_history, student_id)

            # Step 3: Validate
            if not validate_cypher(cypher_query):
                reply = "⚠️ I couldn't safely process that request."

            else:
                # Step 4: Run query
                results = run_cypher(cypher_query)

                # Step 5: Generate smart answer (🔥 THIS IS THE BIG UPGRADE)
                reply = generate_answer(user_query, cypher_query, results)

        # 🟡 OTHER
        else:
            reply = "I can help with university data like courses, faculty, and students."

        # 🔥 Save assistant reply
        conversation_history.append({"role": "assistant", "content": reply})

        return {"reply": reply}

    except Exception as e:
        return {"reply": f"Error: {str(e)}"}

# 🔹 LOGIN ENDPOINT
@app.post("/login")
def login(data: LoginInput):
    student_id = data.student_id
    password = data.password

    # 🔥 TEMP HARDCODED USERS (for now)
    users = {
        "VU23CSEN0100218": {"password": "password@1", "name": "Manoj"},
        "VU23CSEN0200305": {"password": "password@2", "name": "Kavya"},
        "VU22CSEN0300447": {"password": "password@3", "name": "Harshita"}
    }

    if student_id in users and users[student_id]["password"] == password:
        return {
            "message": "Login successful",
            "student_id": student_id,
            "name": users[student_id]["name"] 
        }

    return {"error": "Invalid credentials"}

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


# 🔹 FORMAT OUTPUT
def format_results(results):
    output = ""

    for r in results:
        for key, value in r.items():
            clean_key = key.split('.')[-1]
            output += f"• {value}\n"

    return output