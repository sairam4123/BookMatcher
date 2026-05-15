"""Load and sort books from ITBooks.xlsx."""

import random

import pandas as pd

# Currency sort priority (lower = cheaper preference)
_CURRENCY_RANK: dict[str, int] = {"INR": 1, "EU": 2, "USD": 3, "UKP": 4}


def load_books(
    xlsx_path: str, n: int | None = None, top: int | None = None
) -> list[dict]:
    """Return a list of book dicts sorted by currency rank then price."""

    if n is not None and top is not None:
        raise ValueError("Cannot specify both n and top parameters.")

    df = pd.read_excel(xlsx_path, sheet_name="IT", dtype={"ISBN": str})

    # Normalise currency column (strip whitespace)
    df["CURR"] = df["CURR"].astype(str).str.strip().str.upper()
    df["currency_rank"] = df["CURR"].map(_CURRENCY_RANK).fillna(99).astype(int)

    # Ensure Price is numeric; rows with missing price go last
    df["Price"] = pd.to_numeric(df["Price"], errors="coerce")
    df = df.sort_values(["currency_rank", "Price"], na_position="last").reset_index(
        drop=True
    )

    books = []
    for _, row in df.iterrows():
        isbn = str(row["ISBN"]).strip().replace("-", "").replace(" ", "")
        books.append(
            {
                "isbn": isbn,
                "title": str(row.get("Title of the Book", "")).strip(),
                "author": str(row.get("Second Author", "")).strip(),
                "publication": str(row.get("Publication", "")).strip(),
                "currency": str(row.get("CURR", "")).strip(),
                "price": row.get("Price"),
            }
        )

    if n is not None:
        books = random.sample(books, min(n, len(books)))
    if top is not None:
        books = books[:top]
    return books
