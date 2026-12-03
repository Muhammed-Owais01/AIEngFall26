"""
Step 5 (Assignment Part A): test questions + one retrieval improvement

Builds two in-memory ChromaDB collections from the same 7 files:

    baseline : one file = one document           (what steps/01 and the starter do)
    chunked  : one HEADING section = one document, with metadata {source, section}

Then runs the same test questions against both and prints, per question:
the retrieved file(s), the distance, and whether the expected source/section came back.

    uv run python steps/05_retrieval_compare.py
"""

import os

os.environ["TQDM_DISABLE"] = "1"

from pathlib import Path

import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

from server.indexer import chunk_document

DOCUMENTS_PATH = Path(__file__).parent.parent / "data" / "documents"
EMBEDDING_MODEL = "intfloat/multilingual-e5-small"
DOCUMENT_PREFIX = "passage: "
QUERY_PREFIX = "query: "
TOP_K = 3

# (question, expected source file, a phrase that proves the right passage came back)
QUESTIONS = [
    ("What time do you close on Friday?", "hours_access.txt", "Friday: 8:00 to 22:00"),
    ("Can I bring my dog?", "faq.txt", "Dogs are welcome on the small terrace"),
    ("Is there anything vegan to eat?", "allergens.txt", "Fully plant based"),
    ("How much is a flat white?", "menu_drinks.txt", "Flat white"),
    ("Where can I charge my laptop?", "faq.txt", "six sockets"),
    ("Who started the cafe and why?", "story.txt", ""),
    ("How long are staff breaks?", "staff_handbook.txt", "Breaks are thirty minutes"),
    ("Is there gluten free bread?", "allergens.txt", "no gluten free bread"),
]


def build(name: str, ids: list[str], docs: list[str], metas: list[dict], ef) -> chromadb.Collection:
    col = chromadb.Client().create_collection(name=name, embedding_function=ef)
    col.add(ids=ids, documents=[DOCUMENT_PREFIX + d for d in docs], metadatas=metas)
    return col


def main() -> None:
    ef = SentenceTransformerEmbeddingFunction(model_name=EMBEDDING_MODEL)
    files = [(p.name, p.read_text(encoding="utf-8")) for p in sorted(DOCUMENTS_PATH.glob("*.txt"))]

    baseline = build(
        "baseline",
        [n for n, _ in files],
        [c for _, c in files],
        [{"source": n, "section": "(whole file)"} for n, _ in files],
        ef,
    )

    chunks = [ch for n, c in files for ch in chunk_document(n, c)]
    chunked = build(
        "chunked",
        [ch["id"] for ch in chunks],
        [ch["text"] for ch in chunks],
        [{"source": ch["source"], "section": ch["section"]} for ch in chunks],
        ef,
    )
    print(f"baseline: {baseline.count()} documents | chunked: {chunked.count()} sections\n")

    score = {"baseline": [0, 0, 0], "chunked": [0, 0, 0]}  # top1 hits, phrase-in-top1, chars returned
    for question, expected, phrase in QUESTIONS:
        print("=" * 78)
        print(f"Q: {question}    (expected: {expected})")
        for label, col in (("baseline", baseline), ("chunked", chunked)):
            r = col.query(query_texts=[QUERY_PREFIX + question], n_results=TOP_K)
            metas, dists, docs = r["metadatas"][0], r["distances"][0], r["documents"][0]
            top1_ok = metas[0]["source"] == expected
            phrase_ok = (phrase.lower() in docs[0].lower()) if phrase else top1_ok
            chars = sum(len(d) for d in docs)
            s = score[label]
            s[0] += top1_ok
            s[1] += phrase_ok
            s[2] += chars
            print(f"  [{label}]  top-1 correct: {'YES' if top1_ok else 'NO '}   context sent: {chars} chars")
            for m, d, doc in zip(metas, dists, docs):
                snippet = " ".join(doc.removeprefix(DOCUMENT_PREFIX).split())[:90]
                print(f"     {d:.3f}  {m['source']:<20} {m['section']:<22} | {snippet}...")

    n = len(QUESTIONS)
    print("\n" + "=" * 78)
    print(f"{'':10}{'top-1 source correct':>22}{'answer text in top-1':>22}{'avg chars (top-3)':>20}")
    for label, (a, b, c) in score.items():
        print(f"{label:10}{f'{a}/{n}':>22}{f'{b}/{n}':>22}{c // n:>20}")


if __name__ == "__main__":
    main()
