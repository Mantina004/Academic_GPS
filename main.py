from neo4j import GraphDatabase
from cypher_generator import generate_cypher, validate_cypher
from groq import Groq
import os
from dotenv import load_dotenv

load_dotenv()

# =========================
# CONFIG
# =========================
NEO4J_URI = "bolt://localhost:7687"
NEO4J_USER = "neo4j"
NEO4J_PASSWORD = "neo4j123"

import os

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
# =========================
# INIT CLIENTS
# =========================
driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
llm_client = Groq(api_key=GROQ_API_KEY)


# =========================
# RUN CYPHER
# =========================
def run_cypher(query):
    with driver.session() as session:
        result = session.run(query)
        return [record.data() for record in result]


# =========================
# GENERATE FINAL ANSWER
# =========================
def generate_answer(user_query, cypher_query, results, rag_context=""):
    context_section = f"\n{rag_context}\n" if rag_context else ""

    prompt = f"""You are an academic assistant.

User question:
{user_query}

Cypher query used:
{cypher_query}
{context_section}
Results from database:
{results}

Generate a strictly concise, conversational answer based on the results.
DO NOT repeat the same information twice. For example, if you generate a Markdown table, DO NOT also write out the information as a bulleted list.
If the results are empty [], DO NOT give a verbose, robotic breakdown of Cypher failures. Give a brief, conversational explanation inferring why the specific data might not exist (e.g., "It looks like none of those courses have 'lenient' faculty assigned right now!"). Keep it human and polite.
"""

    response = llm_client.chat.completions.create(
        model="openai/gpt-oss-120b",
        temperature=0.3,
        messages=[
            {"role": "system", "content": """You explain academic results clearly and conversationally. 
Use the Relevant Context section (if present) to enrich your answer with specific details. 

CRITICAL RULE: Only include details about 'Teaching Style' if the user's question specifically mentions faculty names, professors, or asks about teaching methods/strictness. 
For general course lists (e.g. 'what courses do I have?'), OMIT the teaching style column or details entirely. 
Focus your course list tables on 'Course' and 'Faculty' only, unless methods are requested."""},
            {"role": "user", "content": prompt}
        ]
    )

    return response.choices[0].message.content.strip()

# =====================
def run_query(cypher):
    from neo4j import GraphDatabase

    driver = GraphDatabase.driver(
        "bolt://localhost:7687",
        auth=("neo4j", "neo4j123")
    )

    with driver.session() as session:
        result = session.run(cypher)
        return [record.data() for record in result]
# =========================
# MAIN LOOP
# =========================

conversation_history = []

def main():
    print("\n🎓 Academic GPS is ready! Type 'exit' to quit.\n")

    while True:
        user_query = input("💬 Ask: ")

        if user_query.lower() == "exit":
            break

        try:
            # Step 1: Generate Cypher
            conversation_history.append({"role": "user", "content": user_query})
            cypher_query = generate_cypher(user_query, conversation_history)
            print("\n🔍 Generated Cypher:\n", cypher_query)

            # Step 2: Validate
            if not validate_cypher(cypher_query):
                print("\n❌ Unsafe query generated. Skipping...")
                continue

            # Step 3: Run Query
            results = run_cypher(cypher_query)
            print("\nRaw Results:\n", results)

            # Step 4: Generate Final Answer
            final_answer = generate_answer(user_query, cypher_query, results)

            print("\nAnswer:\n", final_answer)

        except Exception as e:
            print("\nError:", str(e))


# =========================
# ENTRY POINT
# =========================
if __name__ == "__main__":
    main()