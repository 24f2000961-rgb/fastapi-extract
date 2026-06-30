import re
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class InvoiceRequest(BaseModel):
    text: Optional[str] = ""


class ExtractedInvoice(BaseModel):
    vendor: str
    amount: float
    currency: str
    date: str


CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP"}
VENDOR_SUFFIXES = (
    r"Ltd|Industries|Inc|LLC|Corp|Corporation|Co|GmbH|Group|"
    r"Solutions|Enterprises|Technologies|Partners|Holdings"
)


def extract_vendor(text: str) -> str:
    # Look for a capitalized phrase ending in a common company suffix
    pattern = re.compile(
        r"\b([A-Z][A-Za-z0-9&\-\.]*(?:\s+[A-Z][A-Za-z0-9&\-\.]*)*\s+(?:"
        + VENDOR_SUFFIXES
        + r")\.?)",
    )
    m = pattern.search(text)
    if m:
        return m.group(1).strip()

    # fallback: look for "From:" / "Vendor:" / "Bill from:" labels
    m = re.search(r"(?:Vendor|From|Bill from)\s*:\s*([^\n,]+)", text, re.IGNORECASE)
    if m:
        return m.group(1).strip()

    return "Unknown Vendor"


def extract_currency(text: str) -> str:
    m = re.search(r"\b(USD|EUR|GBP)\b", text, re.IGNORECASE)
    if m:
        return m.group(1).upper()
    for symbol, code in CURRENCY_SYMBOLS.items():
        if symbol in text:
            return code
    return "USD"


def extract_amount(text: str) -> float:
    # Prefer amounts explicitly tied to "total" / "due" / "amount"
    label_pattern = re.compile(
        r"(?:total\s*due|amount\s*due|total|due|amount)\s*[:\-]?\s*"
        r"(?:USD|EUR|GBP|\$|€|£)?\s*([\d,]+(?:\.\d{1,2})?)",
        re.IGNORECASE,
    )
    m = label_pattern.search(text)
    if m:
        return float(m.group(1).replace(",", ""))

    # fallback: number directly preceding/following a currency code or symbol
    m = re.search(r"(?:USD|EUR|GBP|\$|€|£)\s*([\d,]+(?:\.\d{1,2})?)", text, re.IGNORECASE)
    if m:
        return float(m.group(1).replace(",", ""))

    m = re.search(r"([\d,]+(?:\.\d{1,2})?)\s*(?:USD|EUR|GBP)", text, re.IGNORECASE)
    if m:
        return float(m.group(1).replace(",", ""))

    # last resort: any decimal number
    m = re.search(r"([\d,]+\.\d{2})", text)
    if m:
        return float(m.group(1).replace(",", ""))

    return 0.0


def extract_date(text: str) -> str:
    m = re.search(r"\d{4}-\d{2}-\d{2}", text)
    if m:
        return m.group(0)

    # fallback formats like 01/15/2026 or 15-01-2026 -> not guaranteed correct order,
    # but better than nothing
    m = re.search(r"(\d{4})[/\.](\d{2})[/\.](\d{2})", text)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"

    return "2026-01-01"


@app.post("/extract", response_model=ExtractedInvoice)
async def extract(payload: InvoiceRequest):
    text = payload.text or ""

    if not text.strip():
        return JSONResponse(
            content={"vendor": "Unknown Vendor", "amount": 0.0, "currency": "USD", "date": "2026-01-01"}
        )

    vendor = extract_vendor(text)
    currency = extract_currency(text)
    amount = extract_amount(text)
    date = extract_date(text)

    return ExtractedInvoice(vendor=vendor, amount=amount, currency=currency, date=date)
