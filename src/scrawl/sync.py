import tempfile
from pathlib import Path

from scrawl.db import get_connection, init_schema, upsert_notebook, upsert_page, get_notebook_sync_time
from scrawl.drive import get_drive_service, find_goodnotes_folder, get_target_folders, list_pdfs_recursive, download_pdf
from scrawl.pdf import pdf_pages_to_base64
from scrawl.transcribe import transcribe_pages
from scrawl.embed import embed_texts
from scrawl.changes import category_from_path, needs_sync, parse_drive_time


def sync_notes(force: bool = False) -> dict:
    service = get_drive_service()
    conn = get_connection()
    init_schema(conn)

    root_folder_id = find_goodnotes_folder(service)
    if not root_folder_id:
        conn.close()
        return {"status": "error", "message": "GoodNotes folder not found in Drive"}

    target_folders = get_target_folders(service, root_folder_id)

    pdfs = []
    for folder in target_folders:
        pdfs.extend(list_pdfs_recursive(service, folder["id"], folder["name"]))
    synced = 0
    skipped = 0

    for pdf_info in pdfs:
        file_id = pdf_info["id"]
        name = pdf_info["name"]
        folder_path = pdf_info.get("folder_path", "")
        category = category_from_path(folder_path)
        modified = parse_drive_time(pdf_info["modifiedTime"])

        last_sync = None if force else get_notebook_sync_time(conn, file_id)
        if not needs_sync(last_sync, modified, force):
            skipped += 1
            continue

        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = Path(tmpdir) / f"{file_id}.pdf"
            download_pdf(service, file_id, pdf_path)

            images = pdf_pages_to_base64(pdf_path)
            if not images:
                skipped += 1
                continue

            transcriptions = transcribe_pages(images)
            embeddings = embed_texts(transcriptions)

            notebook_id = upsert_notebook(conn, file_id, name, modified, folder_path, category)
            for i, (text, emb) in enumerate(zip(transcriptions, embeddings)):
                upsert_page(conn, notebook_id, i + 1, text, emb)

        synced += 1
        print(f"Synced: {folder_path}/{name} ({len(images)} pages)")

    conn.close()
    return {"status": "ok", "synced": synced, "skipped": skipped, "total": len(pdfs)}
