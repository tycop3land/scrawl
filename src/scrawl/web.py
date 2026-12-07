from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from scrawl.sync import sync_notes
from scrawl.cron import get_cron_schedule, set_cron_schedule, toggle_cron, remove_cron
from scrawl.db import (
    get_connection,
    list_notebooks as db_list_notebooks,
    list_categories as db_list_categories,
    get_notebook_pages,
    get_tags,
    add_tag,
    remove_tag,
)

app = FastAPI(title="Scrawl")
templates = Jinja2Templates(directory=str(Path(__file__).parent.parent.parent / "templates"))


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse(request, "dashboard.html")


@app.get("/notebooks/view", response_class=HTMLResponse)
async def notebooks_page(request: Request):
    return templates.TemplateResponse(request, "notebooks.html")


@app.post("/sync")
async def trigger_sync(request: Request):
    body = await request.json() if request.headers.get("content-type") == "application/json" else {}
    force = body.get("force", False) if body else False
    result = sync_notes(force=force)
    return result


@app.get("/status")
async def get_status():
    conn = get_connection()
    notebooks = db_list_notebooks(conn)
    categories = db_list_categories(conn)
    total_pages = sum(n["page_count"] for n in notebooks)
    latest_sync = max((n["last_synced_at"] for n in notebooks if n["last_synced_at"]), default=None)
    conn.close()
    return {
        "notebook_count": len(notebooks),
        "page_count": total_pages,
        "category_count": len(categories),
        "categories": categories,
        "last_sync": latest_sync,
    }


@app.get("/notebooks")
async def get_notebooks():
    conn = get_connection()
    notebooks = db_list_notebooks(conn)
    for nb in notebooks:
        nb["tags"] = get_tags(conn, nb["id"])
    conn.close()
    return {"notebooks": notebooks}


@app.get("/notebooks/{notebook_id}/pages")
async def get_pages(notebook_id: int):
    conn = get_connection()
    pages = get_notebook_pages(conn, notebook_id)
    conn.close()
    return {"pages": pages}


@app.post("/notebooks/{notebook_id}/tags")
async def add_notebook_tag(notebook_id: int, request: Request):
    body = await request.json()
    tag = body.get("tag", "").strip()
    if not tag:
        return {"error": "No tag provided"}
    conn = get_connection()
    add_tag(conn, notebook_id, tag)
    tags = get_tags(conn, notebook_id)
    conn.close()
    return {"tags": tags}


@app.delete("/notebooks/{notebook_id}/tags/{tag}")
async def remove_notebook_tag(notebook_id: int, tag: str):
    conn = get_connection()
    remove_tag(conn, notebook_id, tag)
    tags = get_tags(conn, notebook_id)
    conn.close()
    return {"tags": tags}


@app.get("/cron")
async def get_cron():
    return get_cron_schedule()


@app.post("/cron")
async def update_cron(request: Request):
    body = await request.json()
    return set_cron_schedule(
        hour=int(body["hour"]),
        minute=int(body["minute"]),
        days=body["days"],
        enabled=body.get("enabled", True),
    )


@app.post("/cron/toggle")
async def toggle_cron_schedule(request: Request):
    body = await request.json()
    return toggle_cron(body.get("enabled", True))


@app.delete("/cron")
async def delete_cron():
    return remove_cron()
