from neo4j import GraphDatabase
import json

# =========================
# CONFIGURATION
# =========================
URI = "bolt://localhost:7687"
USERNAME = "neo4j"
PASSWORD = "neo4j123"

DOMAINS_FILE = "data/domains_new.json"
COURSES_FILE = "data/courses_new.json"
STUDENTS_FILE = "data/students_new.json"
FACULTY_FILE = "data/faculty_new.json"
REGISTRATIONS_FILE = "data/registrations_updated_final.json"
REVIEWS_FILE = "data/reviews_new.json"

# =========================
# DRIVER SETUP
# =========================
def get_driver():
    return GraphDatabase.driver(URI, auth=(USERNAME, PASSWORD))


# =========================
# LOAD JSON
# =========================
def load_json(file_path):
    with open(file_path, "r") as f:
        return json.load(f)


# =========================
# CLEAR DATABASE (optional)
# =========================
def clear_database(driver):
    with driver.session() as session:
        session.execute_write(lambda tx: tx.run("MATCH (n) DETACH DELETE n"))


# =========================
# CONSTRAINTS
# =========================
def create_constraints(driver):
    with driver.session() as session:
        session.execute_write(_create_domain_constraint)
        session.execute_write(_create_skill_constraint)
        session.execute_write(_create_career_constraint)
        session.execute_write(_create_topic_constraint)
        session.execute_write(_create_course_constraint)
        session.execute_write(_create_student_constraint)
        session.execute_write(_create_faculty_constraint)
        session.execute_write(_create_registration_constraint)
        session.execute_write(_create_review_constraint)

def _create_domain_constraint(tx):
    tx.run("""
    CREATE CONSTRAINT domain_id IF NOT EXISTS
    FOR (d:Domain) REQUIRE d.domain_id IS UNIQUE
    """)


def _create_skill_constraint(tx):
    tx.run("""
    CREATE CONSTRAINT skill_name IF NOT EXISTS
    FOR (s:Skill) REQUIRE s.name IS UNIQUE
    """)


def _create_career_constraint(tx):
    tx.run("""
    CREATE CONSTRAINT career_name IF NOT EXISTS
    FOR (c:Career) REQUIRE c.name IS UNIQUE
    """)


def _create_topic_constraint(tx):
    tx.run("""
    CREATE CONSTRAINT topic_name IF NOT EXISTS
    FOR (t:Topic) REQUIRE t.name IS UNIQUE
    """)

def _create_course_constraint(tx):
    tx.run("""
    CREATE CONSTRAINT course_id IF NOT EXISTS
    FOR (c:Course) REQUIRE c.course_id IS UNIQUE
    """)

def _create_student_constraint(tx):
    tx.run("""
    CREATE CONSTRAINT student_id IF NOT EXISTS
    FOR (s:Student) REQUIRE s.student_id IS UNIQUE
    """)

def _create_faculty_constraint(tx):
    tx.run("""
    CREATE CONSTRAINT faculty_id IF NOT EXISTS
    FOR (f:Faculty) REQUIRE f.faculty_id IS UNIQUE
    """)

def _create_registration_constraint(tx):
    tx.run("""
    CREATE CONSTRAINT registration_id IF NOT EXISTS
    FOR (r:Registration) REQUIRE r.registration_id IS UNIQUE
    """)

def _create_review_constraint(tx):
    tx.run("""
    CREATE CONSTRAINT review_id IF NOT EXISTS
    FOR (r:Review) REQUIRE r.review_id IS UNIQUE
    """)


# =========================
# LOAD DOMAINS
# =========================
def load_domains(driver, domains_data):
    with driver.session() as session:
        for domain in domains_data:
            session.execute_write(_merge_domain, domain)


def _merge_domain(tx, domain):
    tx.run("""
    MERGE (d:Domain {domain_id: $domain_id})
    SET d.name = $name
    """,
    domain_id=domain["domain_id"],
    name=domain["name"]
    )


# =========================
# LOAD SHARED NODES
# =========================
def load_shared_nodes(driver, courses_data):
    with driver.session() as session:
        for course in courses_data:

            # Skills
            for skill in course.get("skills", []):
                session.execute_write(_merge_skill, skill.strip().title())

            # Careers
            for career in course.get("career_paths", []):
                session.execute_write(_merge_career, career.strip().title())

            # Topics (syllabus)
            for topic in course.get("syllabus", []):
                session.execute_write(_merge_topic, topic.strip().title())


def _merge_skill(tx, skill):
    tx.run("""
    MERGE (s:Skill {name: $name})
    """, name=skill)


def _merge_career(tx, career):
    tx.run("""
    MERGE (c:Career {name: $name})
    """, name=career)


def _merge_topic(tx, topic):
    tx.run("""
    MERGE (t:Topic {name: $name})
    """, name=topic)


# =========================
# LOAD COURSES + RELATIONSHIPS
# =========================
def load_courses(driver, courses_data):
    with driver.session() as session:
        for course in courses_data:
            session.execute_write(_create_course, course)

            # Relationships
            session.execute_write(_link_course_domain, course)

            for skill in course.get("skills", []):
                session.execute_write(_link_course_skill, course["course_id"], skill.strip().title())

            for career in course.get("career_paths", []):
                session.execute_write(_link_course_career, course["course_id"], career.strip().title())

            for topic in course.get("syllabus", []):
                session.execute_write(_link_course_topic, course["course_id"], topic.strip().title())

def _create_course(tx, course):
    tx.run("""
    MERGE (c:Course {course_id: $course_id})
    SET c.name = $name,
        c.credits = $credits,
        c.description = $description,
        c.difficulty = $difficulty
    """,
    course_id=course["course_id"],
    name=course["name"],
    credits=course["credits"],
    description=course["description"],
    difficulty=course["difficulty"]
    )

def _link_course_domain(tx, course):
    tx.run("""
    MATCH (c:Course {course_id: $course_id})
    MATCH (d:Domain {domain_id: $domain_id})
    MERGE (c)-[:BELONGS_TO]->(d)
    """,
    course_id=course["course_id"],
    domain_id=course["domain_id"]
    )

def _link_course_skill(tx, course_id, skill):
    tx.run("""
    MATCH (c:Course {course_id: $course_id})
    MATCH (s:Skill {name: $skill})
    MERGE (c)-[:TEACHES]->(s)
    """,
    course_id=course_id,
    skill=skill
    )

def _link_course_career(tx, course_id, career):
    tx.run("""
    MATCH (c:Course {course_id: $course_id})
    MATCH (c2:Career {name: $career})
    MERGE (c)-[:LEADS_TO]->(c2)
    """,
    course_id=course_id,
    career=career
    )

def _link_course_topic(tx, course_id, topic):
    tx.run("""
    MATCH (c:Course {course_id: $course_id})
    MATCH (t:Topic {name: $topic})
    MERGE (c)-[:COVERS]->(t)
    """,
    course_id=course_id,
    topic=topic
    )


# =========================
# LOAD PREREQUISITES
# =========================
def load_prerequisites(driver, courses_data):
    with driver.session() as session:
        for course in courses_data:
            course_id = course["course_id"]

            for prereq in course.get("prerequisites", []):
                session.execute_write(_link_prerequisite, course_id, prereq)

def _link_prerequisite(tx, course_id, prereq_id):
    tx.run("""
    MATCH (c1:Course {course_id: $course_id})
    MATCH (c2:Course {course_id: $prereq_id})
    MERGE (c1)-[:HAS_PREREQUISITE]->(c2)
    """,
    course_id=course_id,
    prereq_id=prereq_id
    )


# =========================
# LOAD STUDENTS
# =========================
def load_students(driver, students_data):
    with driver.session() as session:
        for student in students_data:
            session.execute_write(_create_student, student)

            # Interests → Domain
            for interest in student.get("interests", []):
                session.execute_write(_link_student_interest,
                                      student["student_id"],
                                      interest.strip().title())

            # Completed Courses
            for course in student.get("completed_courses", []):
                session.execute_write(_link_completed_course,
                                      student["student_id"],
                                      course["course_id"],
                                      course["grade"])
                
def _create_student(tx, student):
    tx.run("""
    MERGE (s:Student {student_id: $student_id})
    SET s.name = $name,
        s.current_semester = $semester
    """,
    student_id=student["student_id"],
    name=student["name"],              
    semester=student["current_semester"]
    )

# def _link_student_domain(tx, student_id, domain_name):
#     tx.run("""
#     MATCH (s:Student {student_id: $student_id})
#     MATCH (d:Domain {name: $domain_name})
#     MERGE (s)-[:INTERESTED_IN]->(d)
#     """,
#     student_id=student_id,
#     domain_name=domain_name
#     )

def _link_student_interest(tx, student_id, interest):
    result = tx.run("""
    MATCH (n)
    WHERE (n:Topic OR n:Skill OR n:Career OR n:Domain)
          AND toLower(n.name) CONTAINS toLower($interest)
    MERGE (s:Student {student_id: $student_id})
    MERGE (s)-[:INTERESTED_IN]->(n)
    RETURN count(n) AS matched_count
    """,
    student_id=student_id,
    interest=interest
    )
    if result.single()["matched_count"] == 0:
        tx.run("""
        MATCH (s:Student {student_id: $student_id})
        MERGE (t:Topic {name: $interest})
        MERGE (s)-[:INTERESTED_IN]->(t)
        """,
        student_id=student_id,
        interest=interest
        )

def _link_completed_course(tx, student_id, course_id, grade):
    tx.run("""
    MATCH (s:Student {student_id: $student_id})
    MATCH (c:Course {course_id: $course_id})
    MERGE (s)-[r:COMPLETED]->(c)
    SET r.grade = $grade
    """,
    student_id=student_id,
    course_id=course_id,
    grade=grade
    )


# =========================
# LOAD FACULTY
# =========================
def load_faculty(driver, faculty_data):
    with driver.session() as session:
        for faculty in faculty_data:
            session.execute_write(_create_faculty, faculty)

            # Expertise → Domain
            for expertise in faculty.get("expertise", []):
                session.execute_write(_link_faculty_expertise,
                                      faculty["faculty_id"],
                                      expertise.strip().title())
                
def _create_faculty(tx, faculty):
    tx.run("""
    MERGE (f:Faculty {faculty_id: $faculty_id})
    SET f.name = $name,
        f.bio = $bio,
        f.teaching_style = $style
    """,
    faculty_id=faculty["faculty_id"],
    name=faculty["name"],
    bio=faculty["bio"],
    style=faculty["teaching_style"]
    )

def _link_faculty_expertise(tx, faculty_id, expertise):
    result = tx.run("""
    MATCH (n)
    WHERE (n:Topic OR n:Skill OR n:Career OR n:Domain)
          AND toLower(n.name) CONTAINS toLower($expertise)
    MERGE (f:Faculty {faculty_id: $faculty_id})
    MERGE (f)-[:EXPERT_IN]->(n)
    RETURN count(n) AS matched_count
    """,
    faculty_id=faculty_id,
    expertise=expertise
    )
    if result.single()["matched_count"] == 0:
        tx.run("""
        MATCH (f:Faculty {faculty_id: $faculty_id})
        MERGE (t:Topic {name: $expertise})
        MERGE (f)-[:EXPERT_IN]->(t)
        """,
        faculty_id=faculty_id,
        expertise=expertise
        )


# =========================
# LOAD REGISTRATIONS
# =========================
# def load_registrations(driver, registrations_data):
#     with driver.session() as session:
#         for reg in registrations_data:
#             session.execute_write(_create_registration, reg)
#             session.execute_write(_link_registration_student, reg)
#             session.execute_write(_link_registration_course, reg)
#             session.execute_write(_link_registration_faculty, reg)

def load_registrations(driver, registrations_data, students_data):

    # Create a lookup: (student_id, course_id) → grade
    grade_map = {}
    for student in students_data:
        sid = student["student_id"]
        for course in student.get("completed_courses", []):
            grade_map[(sid, course["course_id"])] = course["grade"]

    with driver.session() as session:
        for r in registrations_data:

            grade = grade_map.get((r["student_id"], r["course_id"]))

            # create registration
            session.execute_write(lambda tx: tx.run("""
                MERGE (r:Registration {registration_id:$id})
                SET r.semester=$sem
            """, id=r["registration_id"], sem=r["semester"]))

            # link student
            session.execute_write(lambda tx: tx.run("""
                MATCH (s:Student {student_id:$sid}), (r:Registration {registration_id:$rid})
                MERGE (s)-[:REGISTERED]->(r)
            """, sid=r["student_id"], rid=r["registration_id"]))

            # 🔥 link course WITH grade (merged from students data)
            session.execute_write(lambda tx: tx.run("""
                MATCH (r:Registration {registration_id:$rid}), (c:Course {course_id:$cid})
                MERGE (r)-[rel:FOR_COURSE]->(c)
                SET rel.grade=$grade
            """, rid=r["registration_id"], cid=r["course_id"], grade=grade))

            # faculty
            session.execute_write(lambda tx: tx.run("""
                MATCH (r:Registration {registration_id:$rid}), (f:Faculty {faculty_id:$fid})
                MERGE (r)-[:TAUGHT_BY]->(f)
            """, rid=r["registration_id"], fid=r["faculty_id"]))

def _create_registration(tx, reg):
    tx.run("""
    MERGE (r:Registration {registration_id: $reg_id})
    SET r.semester = $semester
    """,
    reg_id=reg["registration_id"],
    semester = reg["semester"]
    )

def _link_registration_student(tx, reg):
    tx.run("""
    MATCH (s:Student {student_id: $student_id})
    MATCH (r:Registration {registration_id: $reg_id})
    MERGE (s)-[:REGISTERED]->(r)
    """,
    student_id=reg["student_id"],
    reg_id=reg["registration_id"]
    )

def _link_registration_course(tx, reg):
    tx.run("""
    MATCH (r:Registration {registration_id: $reg_id})
    MATCH (c:Course {course_id: $course_id})
    MERGE (r)-[:FOR_COURSE]->(c)
    """,
    reg_id=reg["registration_id"],
    course_id=reg["course_id"]
    )

def _link_registration_faculty(tx, reg):
    tx.run("""
    MATCH (r:Registration {registration_id: $reg_id})
    MATCH (f:Faculty {faculty_id: $faculty_id})
    MERGE (r)-[:TAUGHT_BY]->(f)
    """,
    reg_id=reg["registration_id"],
    faculty_id=reg["faculty_id"]
    )


# =========================
# LOAD REVIEWS
# =========================
def load_reviews(driver, reviews_data):
    with driver.session() as session:
        for review in reviews_data:
            session.execute_write(_create_review, review)
            session.execute_write(_link_review_student, review)
            session.execute_write(_link_review_course, review)
            session.execute_write(_link_review_faculty, review)

def _create_review(tx, review):
    tx.run("""
    MERGE (r:Review {review_id: $review_id})
    SET r.course_rating = $course_rating,
        r.faculty_rating = $faculty_rating,
        r.course_review = $course_review,
        r.faculty_review = $faculty_review,
        r.difficulty_feedback = $difficulty
    """,
    review_id=review["review_id"],
    course_rating=review["course_rating"],
    faculty_rating=review["faculty_rating"],
    course_review=review["course_review"],
    faculty_review=review["faculty_review"],
    difficulty=review["difficulty_feedback"]
    )

def _link_review_student(tx, review):
    tx.run("""
    MATCH (s:Student {student_id: $student_id})
    MATCH (r:Review {review_id: $review_id})
    MERGE (s)-[:WROTE]->(r)
    """,
    student_id=review["student_id"],
    review_id=review["review_id"]
    )

def _link_review_course(tx, review):
    tx.run("""
    MATCH (r:Review {review_id: $review_id})
    MATCH (c:Course {course_id: $course_id})
    MERGE (r)-[:ABOUT_COURSE]->(c)
    """,
    review_id=review["review_id"],
    course_id=review["course_id"]
    )

def _link_review_faculty(tx, review):
    tx.run("""
    MATCH (r:Review {review_id: $review_id})
    MATCH (f:Faculty {faculty_id: $faculty_id})
    MERGE (r)-[:ABOUT_FACULTY]->(f)
    """,
    review_id=review["review_id"],
    faculty_id=review["faculty_id"]
    )

# =========================
# MAIN
# =========================
if __name__ == "__main__":
    driver = get_driver()

    print("Clearing database...")
    clear_database(driver)

    print("Loading data...")
    domains_data = load_json(DOMAINS_FILE)
    courses_data = load_json(COURSES_FILE)
    students_data = load_json(STUDENTS_FILE)
    faculty_data = load_json(FACULTY_FILE)
    registrations_data = load_json(REGISTRATIONS_FILE)
    reviews_data = load_json(REVIEWS_FILE)

    print("Creating constraints...")
    create_constraints(driver)

    print("Loading domains...")
    load_domains(driver, domains_data)

    print("Loading shared nodes (skills, careers, topics)...")
    load_shared_nodes(driver, courses_data)

    print("Loading courses and relationships...")
    load_courses(driver, courses_data)

    print("Loading prerequisites...")
    load_prerequisites(driver, courses_data)

    print("Loading students...")
    load_students(driver, students_data)

    print("Loading faculty...")
    load_faculty(driver, faculty_data)

    print("Loading registrations...")
    # load_registrations(driver, registrations_data)
    load_registrations(driver, registrations_data, students_data)

    print("Loading reviews...")
    load_reviews(driver, reviews_data)

    print("Done!")

    driver.close()


