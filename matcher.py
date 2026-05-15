"""Match books to syllabus subjects using TF-IDF cosine similarity."""

import re
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np

# Subject-name stop words that dilute signal
_STOP = {
    "introduction", "to", "and", "of", "in", "for", "the", "a", "an",
    "engineering", "technology", "information", "principles", "concepts",
    "fundamentals", "advanced", "applied",
}


def _subject_text(subj: dict) -> str:
    """Build searchable text for a subject."""
    name_tokens = re.sub(r"[^a-z0-9 ]", " ", subj["name"].lower()).split()
    name_expanded = " ".join(name_tokens) + " " + " ".join(name_tokens)  # double weight name
    return (name_expanded + " " + subj.get("content", "")).lower()


def _book_text(book: dict, details: dict) -> str:
    """Build searchable text for a book from Excel data + API details."""
    det = details.get(book["isbn"], {})
    parts = [
        book["title"],
        book["title"],  # double weight title
        book.get("author", ""),
        det.get("description", ""),
        " ".join(det.get("categories", [])),
        " ".join(det.get("toc", [])),
    ]
    return " ".join(p for p in parts if p).lower()


def _title_keyword_bonus(book_title: str, subj_name: str) -> float:
    """
    Small bonus when key terms from the subject name appear in the book title.
    Returns a value in [0, 0.3].
    """
    title_words = set(re.sub(r"[^a-z0-9 ]", " ", book_title.lower()).split())
    subj_words = {
        w for w in re.sub(r"[^a-z0-9 ]", " ", subj_name.lower()).split()
        if w not in _STOP and len(w) > 2
    }
    if not subj_words:
        return 0.0
    overlap = title_words & subj_words
    return 0.3 * (len(overlap) / len(subj_words))


def match_books(
    books: list[dict],
    subjects: dict[str, dict],
    details: dict[str, dict],
) -> list[dict]:
    """
    Compute per-book match scores against all subjects.

    Returns books list with added fields:
        best_subject_code, best_subject_name, best_score, subject_scores
    """
    subject_list = list(subjects.values())
    subject_texts = [_subject_text(s) for s in subject_list]
    book_texts = [_book_text(b, details) for b in books]

    # Fit TF-IDF on combined corpus
    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        min_df=1,
        max_df=0.95,
        sublinear_tf=True,
        strip_accents="unicode",
    )
    all_texts = subject_texts + book_texts
    vectorizer.fit(all_texts)

    subj_matrix = vectorizer.transform(subject_texts)
    book_matrix = vectorizer.transform(book_texts)

    # Shape: (n_books, n_subjects)
    sim = cosine_similarity(book_matrix, subj_matrix)

    enriched = []
    for i, book in enumerate(books):
        scores_row = sim[i]  # similarity to each subject

        # Add title-keyword bonus to each subject
        bonuses = np.array([
            _title_keyword_bonus(book["title"], s["name"])
            for s in subject_list
        ])
        final_scores = scores_row + bonuses

        best_idx = int(np.argmax(final_scores))
        best_subj = subject_list[best_idx]
        best_score = float(final_scores[best_idx])

        # Build per-subject score dict (only subjects with score > 0.05)
        subject_scores = {
            subject_list[j]["code"]: float(final_scores[j])
            for j in range(len(subject_list))
            if final_scores[j] > 0.05
        }

        enriched.append({
            **book,
            "best_subject_code": best_subj["code"],
            "best_subject_name": best_subj["name"],
            "best_score": best_score,
            "subject_scores": subject_scores,
        })

    # Sort by best_score descending
    enriched.sort(key=lambda x: x["best_score"], reverse=True)
    return enriched
