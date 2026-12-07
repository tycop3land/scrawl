from datetime import datetime

import psycopg
from pgvector.psycopg import register_vector

from scrawl.config import NEON_DATABASE_URL, EMBEDDING_DIMENSION, RAG_TOP_K


def get_connection() -> psycopg.Connection:
    conn = psycopg.connect(NEON_DATABASE_URL, autocommit=True)
    register_vector(conn)
    return conn


def init_schema(conn: psycopg.Connection):
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS notebooks (
            id SERIAL PRIMARY KEY,
            drive_file_id TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            folder_path TEXT,
            category TEXT,
            drive_modified_at TIMESTAMPTZ,
            last_synced_at TIMESTAMPTZ DEFAULT NOW()
        )
    """)
    conn.execute(f"""
        CREATE TABLE IF NOT EXISTS pages (
            id SERIAL PRIMARY KEY,
            notebook_id INTEGER REFERENCES notebooks(id) ON DELETE CASCADE,
            page_number INTEGER NOT NULL,
            transcription TEXT NOT NULL,
            embedding vector({EMBEDDING_DIMENSION}),
            created_at TIMESTAMPTZ DEFAULT NOW(),
            UNIQUE(notebook_id, page_number)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS notebook_tags (
            id SERIAL PRIMARY KEY,
            notebook_id INTEGER REFERENCES notebooks(id) ON DELETE CASCADE,
            tag TEXT NOT NULL,
            UNIQUE(notebook_id, tag)
        )
    """)


def upsert_notebook(
    conn: psycopg.Connection,
    drive_file_id: str,
    name: str,
    drive_modified_at: datetime | None = None,
    folder_path: str = "",
    category: str = "",
) -> int:
    row = conn.execute(
        """
        INSERT INTO notebooks (drive_file_id, name, drive_modified_at, folder_path, category, last_synced_at)
        VALUES (%s, %s, %s, %s, %s, NOW())
        ON CONFLICT (drive_file_id) DO UPDATE
            SET name = EXCLUDED.name,
                drive_modified_at = EXCLUDED.drive_modified_at,
                folder_path = EXCLUDED.folder_path,
                category = EXCLUDED.category,
                last_synced_at = NOW()
        RETURNING id
        """,
        (drive_file_id, name, drive_modified_at, folder_path, category),
    ).fetchone()
    return row[0]


def get_notebook_sync_time(conn: psycopg.Connection, drive_file_id: str) -> datetime | None:
    row = conn.execute(
        "SELECT last_synced_at FROM notebooks WHERE drive_file_id = %s",
        (drive_file_id,),
    ).fetchone()
    return row[0] if row else None


def upsert_page(
    conn: psycopg.Connection,
    notebook_id: int,
    page_number: int,
    transcription: str,
    embedding: list[float],
):
    conn.execute(
        """
        INSERT INTO pages (notebook_id, page_number, transcription, embedding)
        VALUES (%s, %s, %s, %s::vector)
        ON CONFLICT (notebook_id, page_number) DO UPDATE
            SET transcription = EXCLUDED.transcription,
                embedding = EXCLUDED.embedding
        """,
        (notebook_id, page_number, transcription, str(embedding)),
    )


def search_pages(
    conn: psycopg.Connection,
    query_embedding: list[float],
    top_k: int = RAG_TOP_K,
    category: str | None = None,
    folder_path: str | None = None,
    tag: str | None = None,
) -> list[dict]:
    conditions = []
    params: list = [str(query_embedding)]

    if category:
        conditions.append("n.category = %s")
        params.append(category)
    if folder_path:
        conditions.append("n.folder_path LIKE %s")
        params.append(f"{folder_path}%")
    if tag:
        conditions.append("EXISTS (SELECT 1 FROM notebook_tags t WHERE t.notebook_id = n.id AND t.tag = %s)")
        params.append(tag)

    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    params.append(top_k)

    rows = conn.execute(
        f"""
        SELECT p.transcription, p.page_number, n.name as notebook_name,
               n.folder_path, n.category,
               p.embedding <=> %s::vector AS distance
        FROM pages p
        JOIN notebooks n ON n.id = p.notebook_id
        {where}
        ORDER BY distance
        LIMIT %s
        """,
        params,
    ).fetchall()
    return [
        {
            "transcription": row[0],
            "page_number": row[1],
            "notebook_name": row[2],
            "folder_path": row[3],
            "category": row[4],
            "distance": row[5],
        }
        for row in rows
    ]


def add_tag(conn: psycopg.Connection, notebook_id: int, tag: str):
    conn.execute(
        "INSERT INTO notebook_tags (notebook_id, tag) VALUES (%s, %s) ON CONFLICT DO NOTHING",
        (notebook_id, tag),
    )


def remove_tag(conn: psycopg.Connection, notebook_id: int, tag: str):
    conn.execute(
        "DELETE FROM notebook_tags WHERE notebook_id = %s AND tag = %s",
        (notebook_id, tag),
    )


def get_tags(conn: psycopg.Connection, notebook_id: int) -> list[str]:
    rows = conn.execute(
        "SELECT tag FROM notebook_tags WHERE notebook_id = %s ORDER BY tag",
        (notebook_id,),
    ).fetchall()
    return [row[0] for row in rows]


def get_notebook_pages(conn: psycopg.Connection, notebook_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT page_number, transcription FROM pages WHERE notebook_id = %s ORDER BY page_number",
        (notebook_id,),
    ).fetchall()
    return [{"page_number": row[0], "transcription": row[1]} for row in rows]


def list_categories(conn: psycopg.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT n.category, COUNT(DISTINCT n.id) as notebook_count, COUNT(p.id) as page_count
        FROM notebooks n
        LEFT JOIN pages p ON p.notebook_id = n.id
        WHERE n.category IS NOT NULL AND n.category != ''
        GROUP BY n.category
        ORDER BY n.category
        """
    ).fetchall()
    return [{"category": row[0], "notebook_count": row[1], "page_count": row[2]} for row in rows]


def get_notebook_by_name(conn: psycopg.Connection, name: str) -> dict | None:
    row = conn.execute(
        """
        SELECT n.id, n.name, n.folder_path, n.category, n.last_synced_at, COUNT(p.id) as page_count
        FROM notebooks n
        LEFT JOIN pages p ON p.notebook_id = n.id
        WHERE LOWER(n.name) LIKE LOWER(%s)
        GROUP BY n.id, n.name, n.folder_path, n.category, n.last_synced_at
        LIMIT 1
        """,
        (f"%{name}%",),
    ).fetchone()
    if not row:
        return None
    return {
        "id": row[0], "name": row[1], "folder_path": row[2],
        "category": row[3], "last_synced_at": row[4], "page_count": row[5],
    }


def list_notebooks(conn: psycopg.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT n.id, n.name, n.folder_path, n.category, n.last_synced_at,
               COUNT(p.id) as page_count
        FROM notebooks n
        LEFT JOIN pages p ON p.notebook_id = n.id
        GROUP BY n.id, n.name, n.folder_path, n.category, n.last_synced_at
        ORDER BY n.folder_path, n.name
        """
    ).fetchall()
    return [
        {
            "id": row[0],
            "name": row[1],
            "folder_path": row[2],
            "category": row[3],
            "last_synced_at": row[4],
            "page_count": row[5],
        }
        for row in rows
    ]
