"""
The indexer

Reads the text files and stores them in ChromaDB.

Assignment improvement (Part A.5): each file is split into its HEADING sections,
one section = one document, with metadata {source, section}. The starter stored
one whole file per document. Compare both with steps/05_retrieval_compare.py.

Uses the multilingual embedding model intfloat/multilingual-e5-small.
"""

import os

# Silence the sentence-transformers progress bars.
os.environ["TQDM_DISABLE"] = "1"

import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
from pathlib import Path
from server.config import CONFIG

# E5 expects a marker on stored documents.
EMBEDDING_FUNCTION = SentenceTransformerEmbeddingFunction(
    model_name=CONFIG["embedding_model"]
)
E5_DOCUMENT_PREFIX = "passage: "


def chunk_document(filename: str, content: str) -> list[dict]:
    """
    Split one cafe file into sections. A paragraph written in CAPITALS is a
    heading and starts a new section; the file's title line is kept on every
    chunk so a chunk still says which document it came from.

    Returns:
        [{"id": "faq.txt#2", "source": "faq.txt", "section": "ANIMALS", "text": "..."}, ...]
    """
    blocks = [b.strip() for b in content.strip().split("\n\n") if b.strip()]
    title = blocks.pop(0) if len(blocks) > 1 and not blocks[0].isupper() else ""

    sections: list[list[str]] = []
    for block in blocks:
        if block.isupper() or not sections:
            sections.append([block])
        else:
            sections[-1].append(block)

    chunks = []
    for i, parts in enumerate(sections):
        heading = parts[0] if parts[0].isupper() else "(intro)"
        chunks.append({
            "id": f"{filename}#{i}",
            "source": filename,
            "section": heading,
            "text": "\n\n".join(([title] if title else []) + parts),
        })
    return chunks


def load_text_files(documents_path: Path) -> list[dict]:
    """
    Read every .txt file in the given folder.

    Returns:
        [{"filename": "xxx.txt", "content": "..."}, ...]
    """
    files = []

    for txt_file in documents_path.glob("*.txt"):
        content = txt_file.read_text(encoding="utf-8")
        files.append({
            "filename": txt_file.name,
            "content": content,
        })
        print(f"  read: {txt_file.name} ({len(content)} chars)")

    return files


def index_documents(
    documents_path: Path,
    chroma_path: Path,
    collection_name: str = "documents",
) -> int:
    """
    Index the text files into ChromaDB, one document per HEADING section.

    Args:
        documents_path: folder holding the .txt files
        chroma_path: where ChromaDB stores its data
        collection_name: name of the collection

    Returns:
        How many sections were indexed.
    """
    print("=== Indexing ===")
    print(f"Documents: {documents_path}")
    print(f"ChromaDB:  {chroma_path}")

    # 1. Read the files
    print("\n[1] Reading the text files")
    files = load_text_files(documents_path)
    print(f"  -> {len(files)} files read")

    if not files:
        print("Warning: no text files found")
        return 0

    # 2. Open ChromaDB in persistent mode
    print("\n[2] Opening ChromaDB")
    client = chromadb.PersistentClient(path=str(chroma_path))

    # Drop any existing collection and start over. Adding an id that already
    # exists does not overwrite it, so rebuilding in place would not work.
    existing = [c.name for c in client.list_collections()]
    if collection_name in existing:
        client.delete_collection(collection_name)
        print(f"  dropped the existing collection '{collection_name}'")

    collection = client.create_collection(
        name=collection_name,
        embedding_function=EMBEDDING_FUNCTION
    )
    print(f"  created collection '{collection_name}'")
    print(f"  embedding model: {CONFIG['embedding_model']}")

    # 3. Split every file into sections and store them. Id = "file.txt#n".
    #    ChromaDB calls EMBEDDING_FUNCTION on each text for us.
    print("\n[3] Indexing (one section = one document)")
    chunks = [ch for f in files for ch in chunk_document(f["filename"], f["content"])]

    collection.add(
        ids=[ch["id"] for ch in chunks],
        documents=[f'{E5_DOCUMENT_PREFIX}{ch["text"]}' for ch in chunks],
        metadatas=[{"source": ch["source"], "section": ch["section"]} for ch in chunks],
    )
    for f in files:
        n = sum(ch["source"] == f["filename"] for ch in chunks)
        print(f"  {f['filename']}: {len(f['content'])} chars -> {n} sections")

    print(f"\n=== Done: {len(files)} files indexed as {len(chunks)} sections ===")
    return len(chunks)


def main() -> None:
    """Entry point for the rag-index command."""
    index_documents(
        documents_path=CONFIG["documents_path"],
        chroma_path=CONFIG["chroma_path"],
    )


# When run directly
if __name__ == "__main__":
    main()
