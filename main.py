from neo4j import GraphDatabase
from cypher_generator import generate_cypher, validate_cypher
from groq import Groq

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
def generate_answer(user_query, cypher_query, results):
    prompt = f"""
You are an academic assistant.

User question:
{user_query}

Cypher query used:
{cypher_query}

Results from database:
{results}

Generate a helpful, conversational answer based on the results.
If no results, say you couldn't find relevant data.
"""

    response = llm_client.chat.completions.create(
        model="openai/gpt-oss-120b",
        temperature=0.3,
        messages=[
            {"role": "system", "content": "You explain results clearly."},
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
            print("\n📊 Raw Results:\n", results)

            # Step 4: Generate Final Answer
            final_answer = generate_answer(user_query, cypher_query, results)

            print("\n🤖 Answer:\n", final_answer)

        except Exception as e:
            print("\n⚠️ Error:", str(e))


# =========================
# ENTRY POINT
# =========================
if __name__ == "__main__":
    main()