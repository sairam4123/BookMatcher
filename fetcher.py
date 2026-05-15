"""Async fetch of book metadata via Google Books, Open Library, and Gemini, stored in SQLite."""

import asyncio
import json
import os
import sqlite3
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv()

DB_SCHEMA = """
CREATE TABLE IF NOT EXISTS book_details (
    isbn        TEXT PRIMARY KEY,
    title       TEXT,
    description TEXT,
    categories  TEXT,
    toc         TEXT,
    fetched_at  REAL
);
"""

_GOOGLE_URL = "https://www.googleapis.com/books/v1/volumes"
_OPENLIBRARY_URL = "https://openlibrary.org/api/books"
_GEMINI_MODEL = "gemini-3.1-flash-lite"  # change here to swap models
_GEMINI_URL = (
    f"https://generativelanguage.googleapis.com/v1beta/models"
    f"/{_GEMINI_MODEL}:generateContent"
)

MAX_CONCURRENT = 15
MAX_CONCURRENT_GEMINI = 3  # stay within 15 RPM free-tier limit
REQUEST_TIMEOUT = 20.0


def _init_db(db_path: str) -> None:
    con = sqlite3.connect(db_path)
    con.execute(DB_SCHEMA)
    con.commit()
    con.close()


def _get_cached_isbns(db_path: str) -> set[str]:
    """Return all ISBNs already in the DB — any existing row counts as cached."""
    con = sqlite3.connect(db_path)
    rows = con.execute("SELECT isbn FROM book_details").fetchall()
    con.close()
    return {r[0] for r in rows}


def _save_batch(db_path: str, records: list[dict]) -> None:
    con = sqlite3.connect(db_path)
    con.executemany(
        """INSERT OR REPLACE INTO book_details
           (isbn, title, description, categories, toc, fetched_at)
           VALUES (:isbn, :title, :description, :categories, :toc, :fetched_at)""",
        records,
    )
    con.commit()
    con.close()


async def _fetch_google(client: httpx.AsyncClient, isbn: str) -> dict | None:
    print(f"    Fetching from Google Books for ISBN {isbn}...")
    try:
        r = await client.get(
            _GOOGLE_URL,
            params={
                "q": f"isbn:{isbn}",
                "maxResults": 1,
                "fields": "items(volumeInfo(title,description,categories,tableOfContents,subtitle))",
            },
            timeout=REQUEST_TIMEOUT,
        )
        if r.status_code != 200:
            return None
        data = r.json()
        items = data.get("items")
        if not items:
            return None
        print(f"      Google Books found data for ISBN {isbn}...")
        print(f"      Title: {items[0].get('volumeInfo', {}).get('title', '')}")
        vi = items[0].get("volumeInfo", {})
        desc = vi.get("description") or vi.get("subtitle") or ""
        cats = vi.get("categories", [])
        toc_raw = vi.get("tableOfContents", [])
        toc = [t.get("title", "") for t in toc_raw if isinstance(t, dict)]
        return {
            "title": vi.get("title", ""),
            "description": desc,
            "categories": json.dumps(cats),
            "toc": json.dumps(toc),
        }
    except Exception:
        print(f"    [Google Books] Error fetching details for ISBN {isbn}")
        return None


async def _fetch_openlibrary(client: httpx.AsyncClient, isbn: str) -> dict | None:
    print(f"    [Open Library] Fetching for ISBN {isbn}...")
    try:
        r = await client.get(
            _OPENLIBRARY_URL,
            params={"bibkeys": f"ISBN:{isbn}", "format": "json", "jscmd": "data"},
            timeout=REQUEST_TIMEOUT,
        )
        if r.status_code != 200:
            return None
        data = r.json()
        book_data = data.get(f"ISBN:{isbn}")
        if not book_data:
            return None
        subjects = [
            s.get("name", s) if isinstance(s, dict) else str(s)
            for s in book_data.get("subjects", [])
        ]
        print(f"      [Open Library] Found data for ISBN {isbn}...")
        toc_raw = book_data.get("table_of_contents", [])
        toc = [t.get("title", t) if isinstance(t, dict) else str(t) for t in toc_raw]
        desc_raw = book_data.get("description", "")
        desc = (
            desc_raw.get("value", desc_raw)
            if isinstance(desc_raw, dict)
            else str(desc_raw)
        )
        return {
            "title": book_data.get("title", ""),
            "description": desc,
            "categories": json.dumps(subjects),
            "toc": json.dumps(toc),
        }
    except Exception as e:
        print(f"    [Open Library] Error fetching details for ISBN {isbn}: {e}")
        return None


async def _fetch_gemini(
    client: httpx.AsyncClient,
    sem_gemini: asyncio.Semaphore,
    isbn: str,
    title: str,
    author: str = "",
    publication: str = "",
) -> dict | None:
    """
    Use Gemini to infer description and categories when the book APIs return nothing useful.
    Requires GEMINI_API_KEY environment variable.
    """
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        return None

    print(f"    Fetching from Gemini for ISBN {isbn} - {title}...")

    book_info = f'Book title: "{title}"'
    if author:
        book_info += f"\nAuthor: {author}"
    if publication:
        book_info += f"\nPublisher: {publication}"

    prompt = (
        f"ISBN: {isbn}\n{book_info}\n\n"
        "Write a factual 2-3 sentence description of the subject matter and scope. "
        "Start directly with the topic — no openers like 'This book', 'This text', 'The author', 'Readers will'. "
        "Also provide 5-8 subject category tags relevant to a university IT curriculum. "
        "Return ONLY valid JSON matching this schema exactly:\n"
        '{"description": "...", "categories": ["...", "..."]}'
    )

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "maxOutputTokens": 1024,
            "temperature": 0.2,
            "thinkingConfig": {"thinkingLevel": "minimal"},
        },
    }

    async with sem_gemini:
        try:
            r = await client.post(
                _GEMINI_URL,
                params={"key": api_key},
                json=payload,
                timeout=REQUEST_TIMEOUT,
            )
            if r.status_code != 200:
                print(f"    [Gemini] {r.status_code} for {isbn}: {r.text[:120]}")
                return None
            data = r.json()
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            parsed = json.loads(text)
            desc = parsed.get("description", "").strip()
            cats = parsed.get("categories", [])
            if not desc and not cats:
                return None
            return {
                "title": title,
                "description": desc,
                "categories": json.dumps(cats),
                "toc": "[]",
            }
        except Exception:
            print(f"    [Gemini] Error fetching details for ISBN {isbn}")
            return None


async def _fetch_one(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    sem_gemini: asyncio.Semaphore,
    isbn: str,
    title: str = "",
    author: str = "",
    publication: str = "",
) -> dict:
    async with sem:
        result = await _fetch_google(client, isbn)
        if result is None:
            result = await _fetch_openlibrary(client, isbn)

        # Fill gaps with Gemini when description or categories are still missing
        needs_desc = not (result and result.get("description"))
        needs_cats = not (result and json.loads(result.get("categories", "[]")))
        if needs_desc or needs_cats:
            gemini = await _fetch_gemini(
                client, sem_gemini, isbn, title, author, publication
            )
            if gemini:
                if result is None:
                    result = gemini
                else:
                    if needs_desc:
                        result["description"] = gemini["description"]
                    if needs_cats:
                        result["categories"] = gemini["categories"]

        if result is None:
            result = {"title": "", "description": "", "categories": "[]", "toc": "[]"}
        # Always use the Excel title — APIs / Gemini titles are unreliable for obscure ISBNs
        if title:
            result["title"] = title
        result["isbn"] = isbn
        result["fetched_at"] = time.time()
        return result


async def _fetch_all_async(books: list[dict], db_path: str, progress_cb=None) -> None:
    sem = asyncio.Semaphore(MAX_CONCURRENT)
    sem_gemini = asyncio.Semaphore(MAX_CONCURRENT_GEMINI)
    async with httpx.AsyncClient(follow_redirects=True) as client:
        tasks = [
            _fetch_one(
                client,
                sem,
                sem_gemini,
                b["isbn"],
                b.get("title", ""),
                b.get("author", ""),
                b.get("publication", ""),
            )
            for b in books
        ]
        results = []
        for i, coro in enumerate(asyncio.as_completed(tasks)):
            rec = await coro
            results.append(rec)
            if progress_cb and (i + 1) % 50 == 0:
                progress_cb(i + 1, len(books))
        _save_batch(db_path, results)


def fetch_book_details(books: list[dict], db_path: str) -> None:
    """Fetch details for all books not yet in the DB. Blocking entry point."""
    _init_db(db_path)
    cached = _get_cached_isbns(db_path)
    print(cached, [b["isbn"] for b in books])
    to_fetch = [b for b in books if b["isbn"] not in cached]
    print(
        f"\n[Fetcher] {len(cached)} books already cached, {len(to_fetch)} to fetch..."
    )
    if not to_fetch:
        print("  All book details already cached.")
        return

    gemini_active = bool(os.environ.get("GEMINI_API_KEY"))
    sources = "Google Books -> Open Library" + (" -> Gemini" if gemini_active else "")
    print(
        f"  Fetching details for {len(to_fetch)} books via {sources} (cached: {len(cached)})..."
    )

    def _progress(done: int, total: int) -> None:
        pct = done / total * 100
        print(f"    {done}/{total} ({pct:.0f}%)")

    asyncio.run(_fetch_all_async(to_fetch, db_path, progress_cb=_progress))
    print(f"  Done. Saved to {db_path}")


def load_details_from_db(db_path: str) -> dict[str, dict]:
    """Return {isbn: {description, categories, toc}} from the DB."""
    if not Path(db_path).exists():
        return {}
    con = sqlite3.connect(db_path)
    rows = con.execute(
        "SELECT isbn, description, categories, toc FROM book_details"
    ).fetchall()
    con.close()
    result = {}
    for isbn, desc, cats_json, toc_json in rows:
        cats = json.loads(cats_json or "[]")
        toc = json.loads(toc_json or "[]")
        result[isbn] = {
            "description": desc or "",
            "categories": cats,
            "toc": toc,
        }
    return result
