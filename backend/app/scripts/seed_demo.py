import asyncio
from datetime import date, timedelta
from sqlalchemy import select

from app.ai.embeddings.embedder import embed_texts
from app.core.security import hash_password
from app.db.session import AsyncSessionLocal
from app.learning.revision_planner import build_and_save_sprint_plan
from app.models.chunk import Chunk
from app.models.conversation import Conversation, Message
from app.models.document import Document
from app.models.learning_progress import LearningProgress
from app.models.quiz import Answer, Question, Quiz, QuizAttempt
from app.models.topic import Topic
from app.models.user import User

DEMO_EMAIL = "demo@studymirror.ai"
DEMO_PASSWORD = "DemoPass123!"

SEED_TOPICS = [
    (
        "Normalization & Functional Dependencies",
        "1NF, 2NF, 3NF, BCNF, partial/transitive dependencies, and lossless join decomposition.",
    ),
    (
        "Transactions & ACID Properties",
        "Atomicity, Consistency, Isolation, Durability, serializability, and Two-Phase Locking (2PL).",
    ),
    (
        "B+ Tree Indexing",
        "Balanced multi-level indexing, leaf-node sibling pointers, and range scan performance.",
    ),
    (
        "SQL Joins & Query Optimization",
        "Inner/outer joins, relational algebra equivalence rules, and selection pushdown.",
    ),
]

SEED_CHUNKS = [
    (
        0,
        23,
        "Database Normalization organizes attributes into relations to eliminate insertion, update, "
        "and deletion anomalies. First Normal Form (1NF) requires atomic domain values with no repeating groups. "
        "Second Normal Form (2NF) removes partial dependencies where a non-prime attribute depends on only "
        "part of a composite candidate key.",
    ),
    (
        0,
        24,
        "Third Normal Form (3NF) eliminates transitive dependencies: for every non-trivial functional dependency "
        "X -> A, either X is a superkey or A is a prime attribute. Boyce-Codd Normal Form (BCNF) strengthens 3NF "
        "by requiring X to be a superkey for every non-trivial functional dependency X -> A. Every BCNF decomposition "
        "can preserve lossless joins, though dependency preservation is not always guaranteed.",
    ),
    (
        1,
        31,
        "A database transaction is a logical unit of work governed by ACID properties: Atomicity (all-or-nothing "
        "execution via undo/redo logs), Consistency (preserving integrity constraints), Isolation (concurrent "
        "transactions execute as if serial), and Durability (committed updates survive crashes via Write-Ahead Logging).",
    ),
    (
        1,
        34,
        "Conflict serializability is tested by building a precedence graph; a schedule is conflict serializable "
        "if and only if its precedence graph is acyclic. Strict Two-Phase Locking (Strict 2PL) holds all exclusive "
        "locks until commit or abort, guaranteeing both conflict serializability and cascadeless schedules.",
    ),
    (
        2,
        42,
        "A B+ Tree index stores search keys in internal nodes for routing and places all data record pointers "
        "exclusively in leaf nodes. Leaf nodes are linked as a doubly linked list, allowing range queries like "
        "WHERE salary BETWEEN 50000 AND 90000 to scan sequentially without retraversing internal nodes.",
    ),
    (
        2,
        44,
        "Because internal nodes in a B+ Tree omit data pointers, they achieve a higher fan-out than B-Trees, "
        "keeping tree height logarithmic (typically 3 to 4 disk I/Os for millions of rows). Node splits occur "
        "when an insertion overflows order p, pushing the middle key upward.",
    ),
    (
        3,
        51,
        "Query optimization transforms a SQL query into an equivalent relational algebra plan with minimal I/O cost. "
        "Pushing selection predicates down below join operators dramatically shrinks intermediate relation sizes. "
        "Hash joins outperform nested-loop joins on large unsorted equi-join inputs.",
    ),
]


async def seed_demo() -> None:
    async with AsyncSessionLocal() as db:
        existing_user = (
            await db.execute(select(User).where(User.email == DEMO_EMAIL))
        ).scalar_one_or_none()
        if existing_user:
            print(f"Demo user {DEMO_EMAIL} already exists (id={existing_user.id}). Skipping seed.")
            return

        user = User(
            name="Demo Student",
            email=DEMO_EMAIL,
            hashed_password=hash_password(DEMO_PASSWORD),
        )
        db.add(user)
        await db.flush()

        doc = Document(
            user_id=user.id,
            title="CS301 DBMS Lecture Notes",
            filename="CS301_DBMS_Lecture_Notes.pdf",
            page_count=56,
            chunk_count=len(SEED_CHUNKS),
            status="ready",
        )
        db.add(doc)
        await db.flush()

        topic_rows: list[Topic] = []
        for name, summary in SEED_TOPICS:
            t = Topic(document_id=doc.id, name=name, summary=summary)
            db.add(t)
            topic_rows.append(t)
        await db.flush()

        # Real 768-dim embeddings so live Hybrid RRF Chat works immediately
        embeddings = await embed_texts([c[2] for c in SEED_CHUNKS], task_type="RETRIEVAL_DOCUMENT")

        chunk_rows: list[Chunk] = []
        for idx, ((topic_idx, page_num, content), vec) in enumerate(zip(SEED_CHUNKS, embeddings)):
            c = Chunk(
                document_id=doc.id,
                topic_id=topic_rows[topic_idx].id,
                page_number=page_num,
                chunk_index=idx,
                content=content,
                embedding=vec,
            )
            db.add(c)
            chunk_rows.append(c)
        await db.flush()

        # Seed one grounded Q&A exchange with verified citations
        conv = Conversation(user_id=user.id, document_id=doc.id, title="BCNF vs 3NF")
        db.add(conv)
        await db.flush()
        db.add_all(
            [
                Message(
                    conversation_id=conv.id,
                    role="user",
                    content="What is the difference between 3NF and BCNF?",
                ),
                Message(
                    conversation_id=conv.id,
                    role="assistant",
                    content=(
                        "Third Normal Form (3NF) removes transitive dependencies by requiring that for every "
                        "non-trivial functional dependency X -> A, either X is a superkey or A is a prime attribute (Page 24). "
                        "Boyce-Codd Normal Form (BCNF) is stricter: X must always be a superkey for every non-trivial "
                        "functional dependency X -> A, though dependency preservation is not always guaranteed (Page 24)."
                    ),
                    citations=[
                        {
                            "chunk_id": chunk_rows[1].id,
                            "page_number": 24,
                            "snippet": chunk_rows[1].content[:200] + "...",
                        }
                    ],
                ),
            ]
        )

        # Seed diagnostic quiz + attempt flagging Normalization (33.3%) and Transactions (50.0%)
        quiz = Quiz(user_id=user.id, document_id=doc.id, title="DBMS Diagnostic Checkpoint")
        db.add(quiz)
        await db.flush()

        q_specs = [
            (
                topic_rows[0].id,
                "Which normal form eliminates partial dependencies on a composite candidate key?",
                ["A. 1NF", "B. 2NF", "C. 3NF", "D. BCNF"],
                "B",
                "B",
                "2NF removes partial dependencies where a non-prime attribute depends on part of a composite key.",
                23,
            ),
            (
                topic_rows[0].id,
                "In BCNF, for every non-trivial functional dependency X -> A, what must hold?",
                [
                    "A. A must be a prime attribute",
                    "B. X must be a superkey",
                    "C. A must be a foreign key",
                    "D. X must be atomic only",
                ],
                "B",
                "A",
                "BCNF strengthens 3NF by requiring X to be a superkey for every non-trivial dependency X -> A.",
                24,
            ),
            (
                topic_rows[0].id,
                "Which property is NOT always guaranteed by a BCNF decomposition?",
                [
                    "A. Lossless join",
                    "B. Atomic attributes",
                    "C. Dependency preservation",
                    "D. Elimination of redundancy",
                ],
                "C",
                "A",
                "BCNF decompositions preserve lossless joins, but dependency preservation is not always guaranteed.",
                24,
            ),
            (
                topic_rows[1].id,
                "Which mechanism ensures Durability after a system crash?",
                [
                    "A. Write-Ahead Logging",
                    "B. Precedence Graph",
                    "C. B+ Tree Fan-out",
                    "D. Hash Join",
                ],
                "A",
                "A",
                "Committed updates survive crashes via Write-Ahead Logging.",
                31,
            ),
            (
                topic_rows[1].id,
                "What does Strict Two-Phase Locking (Strict 2PL) guarantee in addition to conflict serializability?",
                [
                    "A. Deadlock freedom",
                    "B. Cascadeless schedules",
                    "C. Zero lock contention",
                    "D. Dependency preservation",
                ],
                "B",
                "A",
                "Holding exclusive locks until commit or abort guarantees cascadeless schedules.",
                34,
            ),
            (
                topic_rows[2].id,
                "Why do B+ Trees execute SQL range queries efficiently?",
                [
                    "A. Internal nodes store full records",
                    "B. Leaf nodes are linked as a doubly linked list",
                    "C. Keys are unsorted in leaf nodes",
                    "D. Tree height grows linearly",
                ],
                "B",
                "B",
                "Linked leaf nodes allow sequential range scans without retraversing internal nodes.",
                42,
            ),
        ]

        attempt = QuizAttempt(
            user_id=user.id,
            quiz_id=quiz.id,
            score=50.0,
            total_questions=len(q_specs),
            correct_count=3,
        )
        db.add(attempt)
        await db.flush()

        for tid, q_prompt, opts, correct, chosen, expl, page in q_specs:
            q_row = Question(
                quiz_id=quiz.id,
                topic_id=tid,
                prompt=q_prompt,
                options=opts,
                correct_answer=correct,
                explanation=expl,
                source_page=page,
            )
            db.add(q_row)
            await db.flush()
            db.add(
                Answer(
                    attempt_id=attempt.id,
                    question_id=q_row.id,
                    topic_id=tid,
                    selected_answer=chosen,
                    is_correct=(chosen == correct),
                )
            )

        # Persist aggregated LearningProgress matching the attempt above
        db.add_all(
            [
                LearningProgress(
                    user_id=user.id,
                    document_id=doc.id,
                    topic_id=topic_rows[0].id,
                    total_attempts=3,
                    correct_attempts=1,
                    accuracy=33.3,
                    is_weak=True,
                ),
                LearningProgress(
                    user_id=user.id,
                    document_id=doc.id,
                    topic_id=topic_rows[1].id,
                    total_attempts=2,
                    correct_attempts=1,
                    accuracy=50.0,
                    is_weak=True,
                ),
                LearningProgress(
                    user_id=user.id,
                    document_id=doc.id,
                    topic_id=topic_rows[2].id,
                    total_attempts=1,
                    correct_attempts=1,
                    accuracy=100.0,
                    is_weak=False,
                ),
            ]
        )
        await db.commit()

        # Generate a 3-day exam sprint plan automatically
        await build_and_save_sprint_plan(
            db,
            user_id=user.id,
            document_id=doc.id,
            exam_date=date.today() + timedelta(days=3),
            daily_hours=2.0,
        )

    print(f"Seeded demo account successfully! Login: {DEMO_EMAIL} / {DEMO_PASSWORD}")


if __name__ == "__main__":
    asyncio.run(seed_demo())
