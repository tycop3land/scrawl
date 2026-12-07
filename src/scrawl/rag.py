import anthropic

from scrawl.config import ANTHROPIC_API_KEY, QA_MODEL, RAG_TOP_K
from scrawl.db import get_connection, search_pages
from scrawl.embed import embed_text


def build_context(results: list[dict]) -> str:
    chunks = []
    for r in results:
        location = r.get("folder_path", "")
        if location:
            location = f" [{location}]"
        chunks.append(
            f"--- {r['notebook_name']}{location}, Page {r['page_number']} ---\n"
            f"{r['transcription']}"
        )
    return "\n\n".join(chunks)


def ask(
    question: str,
    top_k: int = RAG_TOP_K,
    category: str | None = None,
    folder_path: str | None = None,
    tag: str | None = None,
) -> dict:
    if not ANTHROPIC_API_KEY:
        return {
            "answer": "ANTHROPIC_API_KEY is not configured. Set it in .env to enable natural language search.",
            "sources": [],
        }

    query_embedding = embed_text(question)
    conn = get_connection()
    results = search_pages(conn, query_embedding, top_k=top_k, category=category, folder_path=folder_path, tag=tag)
    conn.close()

    if not results:
        return {
            "answer": "I don't have any notes to search yet. Try syncing your notes first.",
            "sources": [],
        }

    context = build_context(results)

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    response = client.messages.create(
        model=QA_MODEL,
        max_tokens=2048,
        system=(
            "You are a helpful assistant that answers questions based on the user's "
            "handwritten notes. Use only the provided note excerpts to answer. "
            "If the answer isn't in the notes, say so. "
            "Always cite which notebook and page number your answer comes from."
        ),
        messages=[
            {
                "role": "user",
                "content": (
                    f"Here are relevant excerpts from my notes:\n\n{context}\n\n"
                    f"Question: {question}"
                ),
            }
        ],
    )

    sources = [
        {"notebook": r["notebook_name"], "page": r["page_number"], "folder_path": r.get("folder_path", "")}
        for r in results
    ]

    return {"answer": response.content[0].text, "sources": sources}
