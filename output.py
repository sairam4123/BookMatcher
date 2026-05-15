"""Write the top-N matched books to an Excel file."""

import pandas as pd


def write_top_books(
    ranked_books: list[dict],
    output_path: str,
    top_n: int = 200,
) -> None:
    """Write the top_n best-matching books to an Excel file."""
    top = ranked_books[:top_n]

    rows = []
    for rank, book in enumerate(top, start=1):
        # Format all matched subjects as "CODE (score)" sorted by score desc
        scored = sorted(
            book.get("subject_scores", {}).items(),
            key=lambda kv: kv[1],
            reverse=True,
        )
        matched_subjects_str = ", ".join(
            f"{code} ({score:.3f})" for code, score in scored[:5]
        )

        rows.append({
            "Rank": rank,
            "ISBN": book["isbn"],
            "Title": book["title"],
            "Author": book["author"],
            "Publication": book["publication"],
            "Currency": book["currency"],
            "Price": book["price"],
            "Best Match Subject": book["best_subject_code"],
            "Best Subject Name": book["best_subject_name"],
            "Match Score": round(book["best_score"], 4),
            "Top Matched Subjects": matched_subjects_str,
        })

    df = pd.DataFrame(rows)

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Top Books")
        ws = writer.sheets["Top Books"]

        # Auto-size columns
        for col in ws.columns:
            max_len = max(
                (len(str(cell.value)) for cell in col if cell.value is not None),
                default=10,
            )
            ws.column_dimensions[col[0].column_letter].width = min(max_len + 2, 60)

    print(f"  Written {len(rows)} books to {output_path}")
