from __future__ import annotations
import io
from typing import List

import fitz  # pymupdf
import numpy as np
import cv2
from PIL import Image
import pytesseract

def _preprocess(img: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    gray = cv2.bilateralFilter(gray, 7, 50, 50)
    thr = cv2.adaptiveThreshold(
        gray, 255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        31, 10
    )
    return thr

def ocr_pdf(file_bytes: bytes, dpi: int = 250) -> str:
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    texts: List[str] = []

    zoom = dpi / 72.0
    mat = fitz.Matrix(zoom, zoom)

    for page in doc:
        pix = page.get_pixmap(matrix=mat, alpha=False)
        img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
        arr = np.array(img)
        proc = _preprocess(arr)
        txt = pytesseract.image_to_string(proc)
        if txt and txt.strip():
            texts.append(txt)

    return "\n".join(texts).strip()
