import base64
from pathlib import Path

import pymupdf


def pdf_pages_to_base64(pdf_path: Path, dpi: int = 150) -> list[str]:
    doc = pymupdf.open(str(pdf_path))
    images = []
    for page in doc:
        mat = pymupdf.Matrix(dpi / 72, dpi / 72)
        pix = page.get_pixmap(matrix=mat)
        images.append(base64.standard_b64encode(pix.tobytes("png")).decode())
    doc.close()
    return images
