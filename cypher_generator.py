from groq import Groq

# =========================
# CONFIG
# =========================

import os

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
client = Groq(api_key=GROQ_API_KEY)

# =========================
# MAIN FUNCTION
# =========================

def _generate_once(user_query: str, history=None, student_id=None) -> str:
    # Normalize
    user_query = normalize_query(user_query)

    # Build prompt
    prompt = build_prompt(user_query, student_id)

    # Call LLM
    messages = [
        {"role": "system", "content": "You are an expert Neo4j Cypher query generator."}
    ]

    # Add conversation history
    if history:
        for msg in history[-6:]:  # last few turns only
            messages.append(msg)

    # Add current prompt
    messages.append({"role": "user", "content": prompt})

    response = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        temperature=0,
        messages=messages
    )

    cypher_query = response.choices[0].message.content.strip()

    # Clean output
    cypher_query = clean_cypher(cypher_query)

    return cypher_query

def generate_cypher(user_query: str, history=None, student_id=None) -> str:
    for attempt in range(2):
        cypher_query = _generate_once(user_query, history, student_id)

        print(f"\n[Attempt {attempt+1}] Generated Cypher:\n{cypher_query}")

        if validate_cypher(cypher_query) and "MATCH" in cypher_query:
            return cypher_query

    return "MATCH (c:Course) RETURN c LIMIT 5"

def classify_intent(query):
    messages = [
        {
            "role": "system",
            "content": """You are an intent classifier for a university knowledge graph system.

Classify the user query into ONE of these:

1. GREETING → greetings, casual talk (hi, hello, hey)
2. KNOWLEDGE_GRAPH_QUERY → ANY question about:
   - courses
   - subjects
   - faculty
   - students
   - domains (AI, web, ML, etc.)
   - recommendations or related items

3. OTHER → anything unrelated (jokes, personal talk, etc.)

IMPORTANT:
- If the query mentions courses, subjects, AI, web, data, faculty → ALWAYS classify as KNOWLEDGE_GRAPH_QUERY
- Even vague queries like "AI courses?" or "web related subjects" → KNOWLEDGE_GRAPH_QUERY

Respond ONLY with one word."""
        },
        {"role": "user", "content": query}
    ]

    response = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=messages,
        temperature=0
    )

    return response.choices[0].message.content.strip()

# =========================
# PROMPT BUILDER
# =========================
def build_prompt(user_query: str, student_id=None) -> str:

    schema = """
Graph Schema:

Nodes:
- Course(course_id, name, credits, description, difficulty)
- Domain(domain_id, name)
- Skill(name)
- Career(name)
- Topic(name)
- Student(student_id, current_semester)
- Faculty(faculty_id, name, rating, teaching_style)
- Review(review_id, course_rating, faculty_rating, difficulty_feedback)
- Registration(registration_id, semester)

Relationships:
- (Course)-[:BELONGS_TO]->(Domain)
- (Course)-[:TEACHES]->(Skill)
- (Course)-[:LEADS_TO]->(Career)
- (Course)-[:COVERS]->(Topic)
- (Course)-[:HAS_PREREQUISITE]->(Course)

- (Student)-[:COMPLETED]->(Course)
- (Student)-[:INTERESTED_IN]->(Domain)

- (Faculty)-[:EXPERT_IN]->(Domain)

- (Student)-[:REGISTERED]->(Registration)
- (Registration)-[:FOR_COURSE]->(Course)
- (Registration)-[:TAUGHT_BY]->(Faculty)

- (Student)-[:WROTE]->(Review)
- (Review)-[:ABOUT_COURSE]->(Course)
- (Review)-[:ABOUT_FACULTY]->(Faculty)
"""

    instructions = """
Instructions:
- Convert the user query into a valid Cypher query using ONLY the given schema.
- Do NOT invent nodes, relationships, or properties.
- Always respect relationship directions exactly as defined.

- Use case-insensitive matching for IDs using toLower().
- NEVER lowercase IDs manually — preserve original values.
- For name matching, use CONTAINS instead of exact match when appropriate.
- Distinguish clearly between:
  • COMPLETED courses (past)
  • REGISTERED courses (current, with faculty)

- Faculty is ONLY connected via Registration:
  (Student)-[:REGISTERED]->(Registration)-[:TAUGHT_BY]->(Faculty)

- When both completed and current courses are asked:
  • Return them separately
  • Do NOT mix them
  • Avoid duplicates between them

- Use aggregation functions when needed:
  • AVG() for ratings
  • COUNT() for popularity

- Use ORDER BY when ranking results.

- If the query is ambiguous (e.g., "courses I should take", "my subjects", "what did I complete"),
  ALWAYS assume it refers to the logged-in student.

- If no specific student_id is mentioned in the query,
  DEFAULT to the logged-in student_id.

- ONLY ignore the logged-in student_id if the query explicitly mentions another student.

- Always include LIMIT 5 for recommendation queries.

- Return ONLY the Cypher query.
- Do NOT include explanations or markdown.
"""

    synonyms = """
Synonyms:
- AI = Artificial Intelligence
- ML = Machine Learning
"""

    examples = """
Examples:

Q: Recommend AI courses
A:
MATCH (d:Domain {name: "Artificial Intelligence"})<-[:BELONGS_TO]-(c:Course)
RETURN c.name LIMIT 5

Q: Best courses based on ratings
A:
MATCH (r:Review)-[:ABOUT_COURSE]->(c:Course)
RETURN c.name, AVG(r.course_rating) AS rating
ORDER BY rating DESC LIMIT 5

Q: Courses that teach Python
A:
MATCH (c:Course)-[:TEACHES]->(:Skill {name: "Python"})
RETURN c.name

Q: Which courses has a student taken and who are the faculty?
A:
MATCH (s:Student)
WHERE toLower(s.student_id) = toLower("STUDENT_ID")

OPTIONAL MATCH (s)-[:REGISTERED]->(r:Registration)-[:FOR_COURSE]->(current:Course)
OPTIONAL MATCH (r)-[:TAUGHT_BY]->(f:Faculty)

WITH s,
     COLLECT(DISTINCT current.name) AS current_course_names,
     COLLECT(DISTINCT {course: current.name, faculty: f.name}) AS current_courses

OPTIONAL MATCH (s)-[:COMPLETED]->(completed:Course)
WHERE NOT completed.name IN current_course_names

RETURN 
COLLECT(DISTINCT completed.name) AS completed_courses,
current_courses

Q: Who is the faculty for a student?
A:
MATCH (s:Student)
WHERE toLower(s.student_id) = toLower("STUDENT_ID")
MATCH (s)-[:REGISTERED]->(r:Registration)-[:TAUGHT_BY]->(f:Faculty)
RETURN DISTINCT f.name

Q: What courses should I take?
A:
MATCH (s:Student)
WHERE toLower(s.student_id) = toLower("STUDENT_ID")
MATCH (s)-[:INTERESTED_IN]->(d:Domain)<-[:BELONGS_TO]-(c:Course)
RETURN c.name LIMIT 5

Q: What are the prerequisites for a course?
A:
MATCH (c:Course {name: "COURSE_NAME"})-[:HAS_PREREQUISITE]->(p:Course)
RETURN p.name

Q: Is a faculty strict?
A:
MATCH (f:Faculty)
WHERE toLower(f.name) CONTAINS toLower("FACULTY_NAME")
RETURN f.teaching_style

Output Rules:
- Output MUST start with MATCH or WITH
- Do NOT include explanations
- Do NOT include backticks or markdown

"""

    prompt = f"""
{schema}

{instructions}

{synonyms}

{examples}

Student Context:
- Logged in student_id = "{student_id}"

CRITICAL RULE:
- By default, ALL queries should be interpreted for THIS student.
- Even if the user does NOT say "my" or "me", assume it refers to this student.
- ALWAYS include this filter unless another student_id is explicitly given.

Example:
MATCH (s:Student)
WHERE toLower(s.student_id) = toLower("{student_id}")

User Query:
{user_query}
"""

    return prompt


# =========================
# NORMALIZATION
# =========================
def normalize_query(query: str) -> str:
    replacements = {
        "AI": "Artificial Intelligence",
        "ML": "Machine Learning"
    }

    q = query
    for k, v in replacements.items():
        q = q.replace(k, v)

    return q


# =========================
# CLEAN OUTPUT
# =========================
def clean_cypher(query: str) -> str:
    """
    Removes markdown formatting if LLM adds it.
    """
    if "```" in query:
        query = query.replace("```cypher", "").replace("```", "").strip()
    return query


# =========================
# SAFETY CHECK
# =========================
def validate_cypher(query: str) -> bool:
    """
    Prevent dangerous queries.
    """
    forbidden = ["DELETE", "CREATE", "SET", "MERGE"]
    return not any(word in query.upper() for word in forbidden)


# =========================
# TEST BLOCK
# =========================
if __name__ == "__main__":
    test_query = "Suggest AI courses with high ratings"

    cypher = generate_cypher(test_query)

    print("\nGenerated Cypher:\n")
    print(cypher)

    if validate_cypher(cypher):
        print("\nQuery is safe to execute.")
    else:
        print("\nWarning: Unsafe query detected!")