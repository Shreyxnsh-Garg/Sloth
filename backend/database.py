"""SQLite Database Layer for SlothOS.

Provides lightweight, local persistence for document metadata,
processing status, extracted text, model extractions, and actionable tasks.
Zero remote database or cloud dependencies.
"""

import sqlite3
import os
import json
import uuid
from contextlib import contextmanager
from typing import Any, Generator
from datetime import datetime, timezone

DEFAULT_DATA_DIR = os.getenv(
    "SLOTHOS_DATA_DIR",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
)


def get_db_path(data_dir: str = DEFAULT_DATA_DIR) -> str:
    os.makedirs(data_dir, exist_ok=True)
    return os.path.join(data_dir, "slothos.db")


def get_connection(data_dir: str = DEFAULT_DATA_DIR) -> sqlite3.Connection:
    db_path = get_db_path(data_dir)
    conn = sqlite3.connect(db_path, timeout=10.0)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def db_session(data_dir: str = DEFAULT_DATA_DIR) -> Generator[sqlite3.Connection, None, None]:
    """Context manager that commits and closes the SQLite connection."""
    conn = get_connection(data_dir)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(data_dir: str = DEFAULT_DATA_DIR) -> None:
    """Initialize database tables and indexes."""
    os.makedirs(data_dir, exist_ok=True)
    with db_session(data_dir) as conn:
        cursor = conn.cursor()
        # Documents Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                original_filename TEXT NOT NULL,
                file_type TEXT NOT NULL,
                file_size INTEGER NOT NULL,
                sha256_hash TEXT NOT NULL UNIQUE,
                storage_path TEXT NOT NULL,
                extracted_text TEXT NOT NULL,
                page_count INTEGER NOT NULL DEFAULT 1,
                char_count INTEGER NOT NULL DEFAULT 0,
                processing_status TEXT NOT NULL,
                error_message TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)
        cursor.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_documents_sha256
            ON documents(sha256_hash);
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_documents_created_at
            ON documents(created_at DESC);
        """)

        # Extractions Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS extractions (
                id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                model_used TEXT NOT NULL,
                summary TEXT NOT NULL,
                missing_information TEXT,
                raw_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
            );
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_extractions_doc
            ON extractions(document_id, created_at DESC);
        """)

        # Tasks Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                document_id TEXT,
                extraction_id TEXT,
                title TEXT NOT NULL,
                description TEXT,
                deadline TEXT,
                deadline_type TEXT NOT NULL DEFAULT 'explicit',
                amount TEXT,
                priority TEXT NOT NULL DEFAULT 'medium',
                status TEXT NOT NULL DEFAULT 'pending',
                evidence_quote TEXT,
                evidence_verified INTEGER NOT NULL DEFAULT 1,
                requires_review INTEGER NOT NULL DEFAULT 0,
                notes TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE SET NULL,
                FOREIGN KEY (extraction_id) REFERENCES extractions(id) ON DELETE SET NULL
            );
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_tasks_doc
            ON tasks(document_id);
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_tasks_status
            ON tasks(status, created_at DESC);
        """)

        # Cross-Document Analyses Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS cross_document_analyses (
                id TEXT PRIMARY KEY,
                document_ids TEXT NOT NULL,
                model_used TEXT NOT NULL,
                summary TEXT NOT NULL,
                findings_json TEXT NOT NULL,
                missing_information TEXT,
                has_partial_data INTEGER NOT NULL DEFAULT 0,
                warning TEXT,
                created_at TEXT NOT NULL,
                relationship_status TEXT DEFAULT 'inconclusive',
                relationship_explanation TEXT,
                related_document_ids TEXT DEFAULT '[]',
                unrelated_document_ids TEXT DEFAULT '[]',
                individual_observations_json TEXT DEFAULT '[]'
            );
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_cross_doc_created_at
            ON cross_document_analyses(created_at DESC);
        """)
        # Conversations Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_conversations_updated_at
            ON conversations(updated_at DESC);
        """)

        # Messages Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                answer_status TEXT,
                sources_json TEXT DEFAULT '[]',
                uncertainties_json TEXT DEFAULT '[]',
                suggested_actions_json TEXT DEFAULT '[]',
                proposed_task_changes_json TEXT DEFAULT '[]',
                verified INTEGER DEFAULT 1,
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
            );
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_messages_conversation
            ON messages(conversation_id, created_at ASC);
        """)

        # Auto-migrate any existing cross_document_analyses tables missing new columns
        cursor.execute("PRAGMA table_info(cross_document_analyses);")
        existing_analysis_cols = {row["name"] for row in cursor.fetchall()}
        new_analysis_cols = {
            "relationship_status": "TEXT DEFAULT 'inconclusive'",
            "relationship_explanation": "TEXT",
            "related_document_ids": "TEXT DEFAULT '[]'",
            "unrelated_document_ids": "TEXT DEFAULT '[]'",
            "individual_observations_json": "TEXT DEFAULT '[]'"
        }
        for col_name, col_type in new_analysis_cols.items():
            if col_name not in existing_analysis_cols:
                cursor.execute(f"ALTER TABLE cross_document_analyses ADD COLUMN {col_name} {col_type};")

        # Auto-migrate messages table for performance and audit fields
        cursor.execute("PRAGMA table_info(messages);")
        existing_msg_cols = {row["name"] for row in cursor.fetchall()}
        new_msg_cols = {
            "total_duration_ms": "REAL",
            "retrieval_duration_ms": "REAL",
            "early_return": "INTEGER DEFAULT 0",
            "model_invoked": "INTEGER DEFAULT 0",
            "model_duration_ms": "REAL"
        }
        for col_name, col_type in new_msg_cols.items():
            if col_name not in existing_msg_cols:
                cursor.execute(f"ALTER TABLE messages ADD COLUMN {col_name} {col_type};")



class DocumentRepository:
    def __init__(self, data_dir: str = DEFAULT_DATA_DIR):
        self.data_dir = data_dir
        init_db(self.data_dir)

    def insert_document(self, doc_data: dict[str, Any]) -> dict[str, Any]:
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO documents (
                    id, original_filename, file_type, file_size,
                    sha256_hash, storage_path, extracted_text,
                    page_count, char_count, processing_status,
                    error_message, created_at, updated_at
                ) VALUES (
                    :id, :original_filename, :file_type, :file_size,
                    :sha256_hash, :storage_path, :extracted_text,
                    :page_count, :char_count, :processing_status,
                    :error_message, :created_at, :updated_at
                );
            """, doc_data)
            return doc_data

    def get_document_by_hash(self, sha256_hash: str) -> dict[str, Any] | None:
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM documents WHERE sha256_hash = ?",
                (sha256_hash,)
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_document_by_id(self, doc_id: str) -> dict[str, Any] | None:
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM documents WHERE id = ?",
                (doc_id,)
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_document(self, doc_id: str) -> dict[str, Any] | None:
        return self.get_document_by_id(doc_id)

    def list_documents(self, include_text: bool = False) -> list[dict[str, Any]]:
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            if include_text:
                cursor.execute("""
                    SELECT
                        id, original_filename, file_type, file_size,
                        sha256_hash, page_count, char_count,
                        extracted_text,
                        processing_status, error_message, created_at, updated_at
                    FROM documents
                    ORDER BY created_at DESC;
                """)
            else:
                cursor.execute("""
                    SELECT
                        id, original_filename, file_type, file_size,
                        sha256_hash, page_count, char_count,
                        processing_status, error_message, created_at, updated_at
                    FROM documents
                    ORDER BY created_at DESC;
                """)
            rows = cursor.fetchall()
            return [dict(row) for row in rows]

    def delete_document(self, doc_id: str) -> bool:
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
            deleted = cursor.rowcount > 0
        if deleted:
            AnalysisRepository(self.data_dir).handle_document_deletion(doc_id)
        return deleted


class TaskRepository:
    def __init__(self, data_dir: str = DEFAULT_DATA_DIR):
        self.data_dir = data_dir
        init_db(self.data_dir)

    def insert_extraction(self, extraction_data: dict[str, Any]) -> dict[str, Any]:
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO extractions (
                    id, document_id, model_used, summary,
                    missing_information, raw_json, created_at
                ) VALUES (
                    :id, :document_id, :model_used, :summary,
                    :missing_information, :raw_json, :created_at
                );
            """, extraction_data)
            return extraction_data

    def get_latest_extraction(self, document_id: str) -> dict[str, Any] | None:
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM extractions
                WHERE document_id = ?
                ORDER BY created_at DESC
                LIMIT 1;
            """, (document_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def insert_task(self, task_data: dict[str, Any]) -> dict[str, Any]:
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO tasks (
                    id, document_id, extraction_id, title, description,
                    deadline, deadline_type, amount, priority, status,
                    evidence_quote, evidence_verified, requires_review,
                    notes, created_at, updated_at
                ) VALUES (
                    :id, :document_id, :extraction_id, :title, :description,
                    :deadline, :deadline_type, :amount, :priority, :status,
                    :evidence_quote, :evidence_verified, :requires_review,
                    :notes, :created_at, :updated_at
                );
            """, task_data)
            return task_data

    def list_tasks(
        self,
        status: str | None = None,
        document_id: str | None = None
    ) -> list[dict[str, Any]]:
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            query = """
                SELECT t.*, d.original_filename as document_filename
                FROM tasks t
                LEFT JOIN documents d ON t.document_id = d.id
                WHERE 1=1
            """
            params: list[Any] = []
            if status:
                query += " AND t.status = ?"
                params.append(status)
            if document_id:
                query += " AND t.document_id = ?"
                params.append(document_id)

            query += " ORDER BY t.created_at DESC;"
            cursor.execute(query, params)
            return [dict(row) for row in cursor.fetchall()]

    def get_all_tasks(self) -> list[dict[str, Any]]:
        return self.list_tasks()

    def create_task(self, task_data: dict[str, Any]) -> dict[str, Any]:
        task_copy = dict(task_data)
        if "id" not in task_copy:
            task_copy["id"] = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        task_copy.setdefault("document_id", None)
        task_copy.setdefault("extraction_id", None)
        task_copy.setdefault("description", "")
        task_copy.setdefault("deadline", None)
        task_copy.setdefault("deadline_type", "explicit")
        task_copy.setdefault("amount", None)
        task_copy.setdefault("priority", "medium")
        task_copy.setdefault("status", "pending")
        task_copy.setdefault("evidence_quote", None)
        task_copy.setdefault("evidence_verified", 1)
        task_copy.setdefault("requires_review", 0)
        task_copy.setdefault("notes", "")
        task_copy.setdefault("created_at", now)
        task_copy.setdefault("updated_at", now)
        return self.insert_task(task_copy)

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT t.*, d.original_filename as document_filename
                FROM tasks t
                LEFT JOIN documents d ON t.document_id = d.id
                WHERE t.id = ?;
            """, (task_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def update_task(self, task_id: str, fields: dict[str, Any]) -> dict[str, Any] | None:
        if not fields:
            return self.get_task(task_id)

        fields["updated_at"] = datetime.now(timezone.utc).isoformat()
        set_clauses = [f"{k} = :{k}" for k in fields.keys()]
        query = f"UPDATE tasks SET {', '.join(set_clauses)} WHERE id = :task_id;"

        params = {**fields, "task_id": task_id}
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            if cursor.rowcount == 0:
                return None
        return self.get_task(task_id)

    def delete_task(self, task_id: str) -> bool:
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            return cursor.rowcount > 0

    def find_duplicate_task(self, document_id: str, title: str, deadline: str | None) -> dict[str, Any] | None:
        """Check if an active task with the same title already exists for this document."""
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM tasks
                WHERE document_id = ?
                  AND LOWER(title) = LOWER(?)
                  AND status != 'dismissed';
            """, (document_id, title.strip()))
            row = cursor.fetchone()
            return dict(row) if row else None


class AnalysisRepository:
    """Repository for persisting and managing Cross-Document Intelligence analyses."""

    def __init__(self, data_dir: str = DEFAULT_DATA_DIR):
        self.data_dir = data_dir
        init_db(self.data_dir)

    def insert_analysis(self, analysis_data: dict[str, Any]) -> dict[str, Any]:
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO cross_document_analyses (
                    id, document_ids, model_used, summary,
                    findings_json, missing_information, has_partial_data,
                    warning, created_at, relationship_status,
                    relationship_explanation, related_document_ids,
                    unrelated_document_ids, individual_observations_json
                ) VALUES (
                    :id, :document_ids, :model_used, :summary,
                    :findings_json, :missing_information, :has_partial_data,
                    :warning, :created_at, :relationship_status,
                    :relationship_explanation, :related_document_ids,
                    :unrelated_document_ids, :individual_observations_json
                );
            """, {
                "relationship_status": "inconclusive",
                "relationship_explanation": "",
                "related_document_ids": "[]",
                "unrelated_document_ids": "[]",
                "individual_observations_json": "[]",
                **analysis_data
            })
            return analysis_data

    def get_analysis(self, analysis_id: str) -> dict[str, Any] | None:
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM cross_document_analyses WHERE id = ?", (analysis_id,))
            row = cursor.fetchone()
            if not row:
                return None
            data = dict(row)
            try:
                data["document_ids"] = json.loads(data["document_ids"])
            except Exception:
                data["document_ids"] = []
            try:
                data["findings"] = json.loads(data["findings_json"])
            except Exception:
                data["findings"] = []
            try:
                data["related_document_ids"] = json.loads(data.get("related_document_ids") or "[]")
            except Exception:
                data["related_document_ids"] = []
            try:
                data["unrelated_document_ids"] = json.loads(data.get("unrelated_document_ids") or "[]")
            except Exception:
                data["unrelated_document_ids"] = []
            try:
                data["individual_observations"] = json.loads(data.get("individual_observations_json") or "[]")
            except Exception:
                data["individual_observations"] = []
            return data

    def find_recent_analysis_for_docs(self, doc_ids: list[str]) -> dict[str, Any] | None:
        """Find the latest analysis for the exact same set of documents.
        Bypasses legacy cached results that lack a valid relationship assessment.
        """
        sorted_ids = sorted(doc_ids)
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM cross_document_analyses ORDER BY created_at DESC LIMIT 20;")
            for row in cursor.fetchall():
                data = dict(row)
                # Requirement: Invalidate or bypass legacy cached results lacking a valid relationship assessment
                rel_status = data.get("relationship_status")
                if not rel_status or rel_status not in {"related", "partially_related", "unrelated", "inconclusive"}:
                    continue

                try:
                    row_ids = sorted(json.loads(data["document_ids"]))
                except Exception:
                    continue
                if row_ids == sorted_ids:
                    data["document_ids"] = row_ids
                    try:
                        data["findings"] = json.loads(data["findings_json"])
                    except Exception:
                        data["findings"] = []
                    try:
                        data["related_document_ids"] = json.loads(data.get("related_document_ids") or "[]")
                    except Exception:
                        data["related_document_ids"] = []
                    try:
                        data["unrelated_document_ids"] = json.loads(data.get("unrelated_document_ids") or "[]")
                    except Exception:
                        data["unrelated_document_ids"] = []
                    try:
                        data["individual_observations"] = json.loads(data.get("individual_observations_json") or "[]")
                    except Exception:
                        data["individual_observations"] = []
                    return data
        return None

    def list_analyses(self, limit: int = 20) -> list[dict[str, Any]]:
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id, document_ids, model_used, summary,
                       missing_information, has_partial_data, warning, created_at,
                       relationship_status, relationship_explanation
                FROM cross_document_analyses
                ORDER BY created_at DESC
                LIMIT ?;
            """, (limit,))
            rows = cursor.fetchall()
            result = []
            for row in rows:
                item = dict(row)
                try:
                    item["document_ids"] = json.loads(item["document_ids"])
                except Exception:
                    item["document_ids"] = []
                result.append(item)
            return result

    def delete_analysis(self, analysis_id: str) -> bool:
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM cross_document_analyses WHERE id = ?", (analysis_id,))
            return cursor.rowcount > 0

    def handle_document_deletion(self, doc_id: str) -> int:
        """Mark analyses referencing deleted document as having partial data."""
        updated = 0
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, document_ids, warning FROM cross_document_analyses;")
            for row in cursor.fetchall():
                analysis_id = row["id"]
                try:
                    ids = json.loads(row["document_ids"])
                except Exception:
                    ids = []
                if doc_id in ids:
                    warning_msg = f"Source document '{doc_id}' was deleted from the library."
                    cursor.execute("""
                        UPDATE cross_document_analyses
                        SET has_partial_data = 1, warning = ?
                        WHERE id = ?;
                    """, (warning_msg, analysis_id))
                    updated += 1
        return updated


class ConversationRepository:
    def __init__(self, data_dir: str = DEFAULT_DATA_DIR):
        self.data_dir = data_dir
        init_db(self.data_dir)

    def create_conversation(self, title: str, conversation_id: str | None = None) -> dict[str, Any]:
        cid = conversation_id or str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO conversations (id, title, created_at, updated_at)
                VALUES (?, ?, ?, ?);
            """, (cid, title, now, now))
            return {
                "id": cid,
                "title": title,
                "created_at": now,
                "updated_at": now
            }

    def get_conversation(self, conversation_id: str) -> dict[str, Any] | None:
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM conversations WHERE id = ?", (conversation_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def list_conversations(self, limit: int = 50) -> list[dict[str, Any]]:
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT c.*, COUNT(m.id) as message_count
                FROM conversations c
                LEFT JOIN messages m ON c.id = m.conversation_id
                GROUP BY c.id
                ORDER BY c.updated_at DESC
                LIMIT ?;
            """, (limit,))
            rows = cursor.fetchall()
            return [dict(row) for row in rows]

    def update_conversation(self, conversation_id: str, title: str | None = None) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            if title:
                cursor.execute("""
                    UPDATE conversations
                    SET title = ?, updated_at = ?
                    WHERE id = ?;
                """, (title, now, conversation_id))
            else:
                cursor.execute("""
                    UPDATE conversations
                    SET updated_at = ?
                    WHERE id = ?;
                """, (now, conversation_id))

    def delete_conversation(self, conversation_id: str) -> bool:
        """Delete a conversation and all its messages. Never touches documents or tasks."""
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            # Explicitly delete messages first to guarantee message cleanup even without pragma foreign_keys
            cursor.execute("DELETE FROM messages WHERE conversation_id = ?;", (conversation_id,))
            cursor.execute("DELETE FROM conversations WHERE id = ?;", (conversation_id,))
            return cursor.rowcount > 0

    def add_message(self, message_data: dict[str, Any]) -> dict[str, Any]:
        """Save a message associated with a conversation."""
        mid = message_data.get("id") or str(uuid.uuid4())
        cid = message_data["conversation_id"]
        role = message_data["role"]
        content = message_data.get("content", "")
        answer_status = message_data.get("answer_status")
        sources_json = (
            json.dumps(message_data.get("sources", []))
            if isinstance(message_data.get("sources"), list)
            else message_data.get("sources_json", "[]")
        )
        uncertainties_json = (
            json.dumps(message_data.get("uncertainties", []))
            if isinstance(message_data.get("uncertainties"), list)
            else message_data.get("uncertainties_json", "[]")
        )
        suggested_actions_json = (
            json.dumps(message_data.get("suggested_actions", []))
            if isinstance(message_data.get("suggested_actions"), list)
            else message_data.get("suggested_actions_json", "[]")
        )
        proposed_task_changes_json = (
            json.dumps(message_data.get("proposed_task_changes", []))
            if isinstance(message_data.get("proposed_task_changes"), list)
            else message_data.get("proposed_task_changes_json", "[]")
        )
        verified = 1 if message_data.get("verified", True) else 0
        total_duration_ms = message_data.get("total_duration_ms")
        retrieval_duration_ms = message_data.get("retrieval_duration_ms")
        early_return = 1 if message_data.get("early_return") else 0
        model_invoked = 1 if message_data.get("model_invoked") else 0
        model_duration_ms = message_data.get("model_duration_ms")
        now = message_data.get("created_at") or datetime.now(timezone.utc).isoformat()

        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO messages (
                    id, conversation_id, role, content, answer_status,
                    sources_json, uncertainties_json, suggested_actions_json,
                    proposed_task_changes_json, verified, created_at,
                    total_duration_ms, retrieval_duration_ms, early_return,
                    model_invoked, model_duration_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """, (
                mid, cid, role, content, answer_status,
                sources_json, uncertainties_json, suggested_actions_json,
                proposed_task_changes_json, verified, now,
                total_duration_ms, retrieval_duration_ms, early_return,
                model_invoked, model_duration_ms
            ))
            # Also update conversation's updated_at
            cursor.execute("""
                UPDATE conversations SET updated_at = ? WHERE id = ?;
            """, (now, cid))

        saved = dict(message_data)
        saved["id"] = mid
        saved["created_at"] = now
        return saved

    def get_messages(self, conversation_id: str, limit: int = 50) -> list[dict[str, Any]]:
        with db_session(self.data_dir) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM messages
                WHERE conversation_id = ?
                ORDER BY created_at ASC
                LIMIT ?;
            """, (conversation_id, limit))
            rows = cursor.fetchall()
            result = []
            for row in rows:
                item = dict(row)
                try:
                    item["sources"] = json.loads(item["sources_json"])
                except Exception:
                    item["sources"] = []
                try:
                    item["uncertainties"] = json.loads(item["uncertainties_json"])
                except Exception:
                    item["uncertainties"] = []
                try:
                    item["suggested_actions"] = json.loads(item["suggested_actions_json"])
                except Exception:
                    item["suggested_actions"] = []
                try:
                    item["proposed_task_changes"] = json.loads(item["proposed_task_changes_json"])
                except Exception:
                    item["proposed_task_changes"] = []
                item["verified"] = bool(item.get("verified", 1))
                item["early_return"] = bool(item.get("early_return", 0))
                item["model_invoked"] = bool(item.get("model_invoked", 0))
                result.append(item)
            return result
