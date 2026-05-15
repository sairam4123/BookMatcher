"""BookMatcher — matches library books to B.Tech IT syllabus subjects."""

from pathlib import Path

SYLLABUS_PDF = "B.Tech.IT.pdf"
BOOKS_XLSX = "ITBooks.xlsx"
DB_PATH = "books.db"
OUTPUT_XLSX = "TopBooks.xlsx"


def main() -> None:
    from syllabus import parse_syllabus, SEM_7_CODES
    from books import load_books
    from fetcher import fetch_book_details, load_details_from_db
    from matcher import match_books
    from output import write_top_books

    # ── Step 1: Parse syllabus ────────────────────────────────────────────────
    print("\n[1/5] Parsing syllabus from PDF...")
    subjects = parse_syllabus(SYLLABUS_PDF)
    print(f"  Found {len(subjects)} subjects:")
    for code, s in subjects.items():
        print(f"    {code}: {s['name']} (p{s['page'] + 1}, L={s['L']} P={s['P']})")

    # ── Step 2: Load books ────────────────────────────────────────────────────
    print("\n[2/5] Loading books from Excel...")
    books = load_books(BOOKS_XLSX)
    print(f"  Loaded {len(books)} books (sorted by currency then price).")
    for b in books[:5]:
        print(f"    {b['isbn']} | {b['currency']} {b['price']:>8} | {b['title'][:60]}")

    # ── Step 3: Fetch book details via API ────────────────────────────────────
    print("\n[3/5] Fetching book details from API...")
    fetch_book_details(books, DB_PATH)
    details = load_details_from_db(DB_PATH)
    enriched_count = sum(
        1
        for isbn in [b["isbn"] for b in books]
        if details.get(isbn, {}).get("description")
    )
    print(
        f"  Details loaded: {len(details)} records, {enriched_count} with descriptions."
    )

    # ── Step 4: Match books to subjects ───────────────────────────────────────
    print("\n[4/5] Matching books to syllabus subjects...")
    ranked = match_books(books, subjects, details)
    print(f"  Scored {len(ranked)} books. Top 5:")
    for b in ranked[:5]:
        print(
            f"    [{b['best_score']:.3f}] {b['title'][:55]:<55} → {b['best_subject_code']}"
        )

    # ── Step 5: Write output ──────────────────────────────────────────────────
    # sem7_ranked = [b for b in ranked if b["best_subject_code"] in SEM_7_CODES]
    print(
        f"\n[5/5] Writing top 1000 sem-7 books to {OUTPUT_XLSX}... ({len(ranked)} matched sem 7)"
    )
    write_top_books(ranked, OUTPUT_XLSX, top_n=500)

    print("\nDone.")


if __name__ == "__main__":
    main()
