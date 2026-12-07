import argparse

from mcp.server.fastmcp import FastMCP

from scrawl.rag import ask
from scrawl.sync import sync_notes
from scrawl.db import (
    get_connection,
    list_notebooks as db_list_notebooks,
    list_categories as db_list_categories,
    get_notebook_by_name,
    get_notebook_pages,
    get_tags,
)


def parse_args():
    parser = argparse.ArgumentParser(description="Scrawl MCP server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
    )
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8100)
    return parser.parse_args()


args = parse_args()

mcp = FastMCP(
    "scrawl",
    host=args.host,
    port=args.port,
    instructions=(
        "Scrawl provides access to the user's handwritten notes from GoodNotes. "
        "Notes are organized by folder path (e.g. Accounts/Acme) and category (top-level folder). "
        "Use search_notes for natural language Q&A. Use get_page to read specific pages. "
        "Use list_categories and list_notebooks for discovery."
    ),
)


@mcp.tool()
def search_notes(
    query: str,
    category: str | None = None,
    folder_path: str | None = None,
    tag: str | None = None,
) -> str:
    """Search handwritten notes using natural language. Returns an answer with source citations.

    Args:
        query: The question to ask about the notes.
        category: Filter to a top-level category (e.g. "Accounts").
        folder_path: Filter to a specific folder path (e.g. "Accounts/Acme").
        tag: Filter to notebooks with a specific tag.
    """
    result = ask(query, category=category, folder_path=folder_path, tag=tag)
    if not result["sources"]:
        return result["answer"]

    answer = result["answer"]
    answer += "\n\n---\nSources:"
    seen = set()
    for s in result["sources"]:
        key = f"{s.get('folder_path', '')}/{s['notebook']}:p{s['page']}"
        if key not in seen:
            seen.add(key)
            path = f"{s['folder_path']}/" if s.get("folder_path") else ""
            name = s["notebook"].replace(".pdf", "")
            answer += f"\n- {path}{name}, page {s['page']}"
    return answer


@mcp.tool()
def list_categories() -> str:
    """List all note categories with notebook and page counts. Use this to discover what's available before searching."""
    conn = get_connection()
    categories = db_list_categories(conn)
    conn.close()
    if not categories:
        return "No categories found. Sync some notebooks first."
    lines = [f"- {c['category']} ({c['notebook_count']} notebooks, {c['page_count']} pages)" for c in categories]
    return "\n".join(lines)


@mcp.tool()
def list_notebooks(category: str | None = None) -> str:
    """List synced notebooks with folder paths, page counts, and tags.

    Args:
        category: Optional category to filter by (e.g. "Accounts").
    """
    conn = get_connection()
    notebooks = db_list_notebooks(conn)
    for nb in notebooks:
        nb["tags"] = get_tags(conn, nb["id"])
    conn.close()

    if category:
        notebooks = [n for n in notebooks if n.get("category") == category]

    if not notebooks:
        return "No notebooks found." if category else "No notebooks synced yet. Run sync_from_drive() first."

    lines = []
    for n in notebooks:
        name = n["name"].replace(".pdf", "")
        tags = f" [{', '.join(n['tags'])}]" if n["tags"] else ""
        lines.append(f"- {n.get('folder_path', '')}/{name} ({n['page_count']} pages){tags}")
    return "\n".join(lines)


@mcp.tool()
def get_page(notebook_name: str, page_number: int) -> str:
    """Read the transcription of a specific page from a notebook.

    Args:
        notebook_name: Full or partial notebook name (e.g. "Equinox" or "Equinox.pdf").
        page_number: The page number to read (1-indexed).
    """
    conn = get_connection()
    notebook = get_notebook_by_name(conn, notebook_name)
    if not notebook:
        conn.close()
        return f"No notebook found matching '{notebook_name}'. Use list_notebooks() to see available notebooks."

    pages = get_notebook_pages(conn, notebook["id"])
    conn.close()

    page = next((p for p in pages if p["page_number"] == page_number), None)
    if not page:
        return f"Page {page_number} not found in {notebook['name']}. This notebook has {len(pages)} pages."

    name = notebook["name"].replace(".pdf", "")
    path = f"{notebook['folder_path']}/" if notebook.get("folder_path") else ""
    return f"## {path}{name} — Page {page_number}\n\n{page['transcription']}"


@mcp.tool()
def get_notebook_summary(notebook_name: str) -> str:
    """Get an overview of a notebook including all page transcriptions.

    Args:
        notebook_name: Full or partial notebook name (e.g. "Equinox").
    """
    conn = get_connection()
    notebook = get_notebook_by_name(conn, notebook_name)
    if not notebook:
        conn.close()
        return f"No notebook found matching '{notebook_name}'. Use list_notebooks() to see available notebooks."

    pages = get_notebook_pages(conn, notebook["id"])
    tags = get_tags(conn, notebook["id"])
    conn.close()

    name = notebook["name"].replace(".pdf", "")
    path = f"{notebook['folder_path']}/" if notebook.get("folder_path") else ""
    header = f"## {path}{name}\n"
    header += f"Category: {notebook.get('category', 'none')} | Pages: {notebook['page_count']}"
    if tags:
        header += f" | Tags: {', '.join(tags)}"

    sections = [header]
    for p in pages:
        sections.append(f"### Page {p['page_number']}\n{p['transcription']}")

    return "\n\n".join(sections)


@mcp.tool()
def sync_from_drive(force: bool = False) -> str:
    """Sync notes from Google Drive. Requires Google credentials to be configured. Set force=True to re-sync all notebooks."""
    from scrawl.config import GOOGLE_CREDENTIALS_PATH
    if not GOOGLE_CREDENTIALS_PATH.exists():
        return "Error: Google credentials not configured on this machine. Sync must be run from the machine with credentials.json."
    result = sync_notes(force=force)
    if result["status"] == "error":
        return f"Error: {result['message']}"
    return f"Synced {result['synced']} notebooks, skipped {result['skipped']} (unchanged), total {result['total']}"


if __name__ == "__main__":
    mcp.run(transport=args.transport)
