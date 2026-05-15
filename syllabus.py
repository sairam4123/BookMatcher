"""Parse the B.Tech IT syllabus from B.Tech.IT.pdf."""

import json
import re
from pathlib import Path

import pdfplumber

# Sem 5-7 codes to include
SEM_7_CODES: set[str] = {"GE3791", "GE3752", "AI3021", "OHS352"}

SEM_5_7_CODES: set[str] = {
    # Sem 5
    "CS3551", "CS3591", "CS3691", "IT3501", "CCS335", "CCS334",
    # Sem 6
    "CCS356", "CCS372", "CCS370", "CCS336", "CCW332",
} | SEM_7_CODES

# Page index (0-based) where sem 5+ content begins (CS3591 is at PDF page 92 → index 91)
SEM_5_START_IDX = 91

_HEADER_RE = re.compile(
    r"^([A-Z]{2,3}[0-9]{3,4})\s+(.+?)\s+L\s+T\s+P\s+C\s*$"
)
_LTPC_RE = re.compile(r"^\s*(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s*$")

_EXCLUDE_NAME_TOKENS = {"LABORATORY", "INTERNSHIP", "INDUCTION"}

# Code prefixes that are never bookable subjects (NCC, open electives, induction)
_EXCLUDE_CODE_PREFIXES = {"NX", "MX", "IP"}


def _is_lab(name: str, L: int, P: int) -> bool:
    """Return True for subjects that are pure labs / not bookable."""
    upper = name.upper()
    if any(tok in upper for tok in _EXCLUDE_NAME_TOKENS):
        return True
    if "PROJECT WORK" in upper:
        return True
    if L == 0 and P > 0:
        return True
    return False


def _should_include(code: str, name: str, page_idx: int, L: int, P: int) -> bool:
    if any(code.startswith(pfx) for pfx in _EXCLUDE_CODE_PREFIXES):
        return False
    if page_idx < SEM_5_START_IDX:
        return not _is_lab(name, L, P)
    return code in SEM_5_7_CODES


def parse_syllabus(pdf_path: str) -> dict[str, dict]:
    """Return {code: {name, content, L, T, P, C, page}} for all included subjects.

    Result is cached in <pdf_path>.cache.json and reused as long as the PDF
    has not been modified.
    """
    pdf = Path(pdf_path)
    cache = pdf.with_suffix(".cache.json")
    mtime = pdf.stat().st_mtime

    if cache.exists():
        cached = json.loads(cache.read_text(encoding="utf-8"))
        if cached.get("mtime") == mtime:
            return cached["subjects"]

    subjects: dict[str, dict] = {}

    state: dict = {
        "code": None, "name": "", "page": -1,
        "L": -1, "T": -1, "P": -1, "C": -1,
        "lines": [],
    }

    def _flush():
        if state["code"] is None:
            return
        if _should_include(state["code"], state["name"], state["page"], state["L"], state["P"]):
            subjects[state["code"]] = {
                "code": state["code"],
                "name": state["name"],
                "L": state["L"], "T": state["T"],
                "P": state["P"], "C": state["C"],
                "page": state["page"],
                "content": " ".join(state["lines"]),
            }

    with pdfplumber.open(pdf_path) as pdf:
        for page_idx in range(23, len(pdf.pages)):  # PDF page 24 onward
            raw = pdf.pages[page_idx].extract_text() or ""
            for line in raw.split("\n"):
                stripped = line.strip()
                m = _HEADER_RE.match(stripped)
                if m:
                    _flush()
                    state["code"] = m.group(1)
                    state["name"] = m.group(2).strip()
                    state["page"] = page_idx
                    state["L"] = state["T"] = state["P"] = state["C"] = -1
                    state["lines"] = []
                elif state["code"] is not None:
                    if state["L"] == -1:
                        lm = _LTPC_RE.match(stripped)
                        if lm:
                            state["L"] = int(lm.group(1))
                            state["T"] = int(lm.group(2))
                            state["P"] = int(lm.group(3))
                            state["C"] = int(lm.group(4))
                    if stripped:
                        state["lines"].append(stripped)

    _flush()
    cache.write_text(
        json.dumps({"mtime": mtime, "subjects": subjects}, ensure_ascii=False),
        encoding="utf-8",
    )
    return subjects
