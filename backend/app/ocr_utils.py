import pytesseract
from PIL import Image
import cv2
import numpy as np
import re
from dateutil import parser
from typing import Dict, Any, List
import fitz  # PyMuPDF

def read_image_bytes_to_pil(file_bytes) -> Image.Image:
    nparr = np.frombuffer(file_bytes, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Cannot decode image")
    # convert BGR -> RGB
    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    pil = Image.fromarray(img)
    return pil

def perform_ocr(pil_image: Image.Image) -> str:
    # Basic configurations for tesseract
    config = "--oem 1 --psm 3"
    text = pytesseract.image_to_string(pil_image, config=config)
    return text

def extract_total(text: str) -> float:
    # Look for lines with total, amount, balance, sum
    candidates = re.findall(r'([Tt]otal|[Aa]mount|[Bb]alance|[Ss]ubtotal)[^\d\n\r]*\$?\s*([0-9]+[\.,]?[0-9]{0,2})', text)
    # candidates: list of tuples (label, amount)
    if candidates:
        # pick largest numeric amount among matches (often total is largest)
        amounts = []
        for _label, amt in candidates:
            try:
                amounts.append(float(amt.replace(',', '')))
            except:
                pass
        if amounts:
            return max(amounts)
    # fallback: any currency-like numbers
    numbers = re.findall(r'\$?\s*([0-9]{1,3}(?:[,\.\s][0-9]{3})*(?:\.[0-9]{1,2})?)', text)
    parsed = []
    for n in numbers:
        try:
            parsed.append(float(n.replace(',', '').replace(' ', '')))
        except:
            pass
    if parsed:
        return max(parsed)
    return None

def extract_date(text: str) -> str:
    # find date-like tokens and try to parse
    # common formats: MM/DD/YYYY, DD/MM/YYYY, YYYY-MM-DD, Jan 1, 2024
    date_tokens = re.findall(r'(\d{1,2}[\/\.-]\d{1,2}[\/\.-]\d{2,4})', text)
    date_tokens += re.findall(r'([A-Za-z]{3,9}\s+\d{1,2},?\s*\d{4})', text)
    for token in date_tokens:
        try:
            dt = parser.parse(token, fuzzy=True, dayfirst=False)
            return dt.date().isoformat()
        except:
            pass
    return None

def extract_vendor(text: str) -> str:
    # Heuristic: vendor often in first non-empty line
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if lines:
        # take first line that contains letters and not generic words
        for l in lines[:5]:
            if len(l) > 2 and not any(word in l.lower() for word in ["invoice", "receipt", "tax", "total", "date"]):
                return l
    return None

def extract_payment_method(text: str) -> str:
    candidates = ["visa", "mastercard", "amex", "american express", "debit", "cash", "credit", "paypal", "upi"]
    lower = text.lower()
    for c in candidates:
        if c in lower:
            return c.title()
    # check for masked card numbers: **** 1234
    m = re.search(r'\*{2,}\s*(\d{2,4})', text)
    if m:
        return f"Card ending {m.group(1)}"
    return None

def pdf_bytes_to_images(file_bytes: bytes, zoom: float = 2.0) -> List[Image.Image]:
    """Convert PDF bytes to a list of PIL Images using PyMuPDF.
    zoom=2.0 roughly targets ~144 DPI (72 * 2). Increase for higher resolution.
    """
    images: List[Image.Image] = []
    with fitz.open(stream=file_bytes, filetype="pdf") as doc:
        mat = fitz.Matrix(zoom, zoom)
        for page in doc:
            pix = page.get_pixmap(matrix=mat, alpha=False)
            mode = "RGB" if not pix.alpha else "RGBA"
            img = Image.frombytes(mode, (pix.width, pix.height), pix.samples)
            if img.mode != "RGB":
                img = img.convert("RGB")
            images.append(img)
    return images
