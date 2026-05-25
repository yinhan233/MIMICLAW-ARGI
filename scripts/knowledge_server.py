#!/usr/bin/env python3
"""
Chroma-backed local RAG-style knowledge server for MimiClaw.

Features:
- Markdown knowledge base loading
- Paragraph chunking with heading context
- Chroma persistent vector storage
- Lightweight local hashed embeddings
- Query-focused answer synthesis
- Persistent manifest for rebuild checks
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Dict, List, Tuple

import chromadb


ROOT = Path(__file__).resolve().parents[1]
KNOWLEDGE_ROOT = ROOT / "spiffs_data" / "config" / "agriculture"
DATA_DIR = ROOT / "data"
CHROMA_DIR = DATA_DIR / "chroma_db"
MANIFEST_PATH = DATA_DIR / "knowledge_manifest.json"
HOST = os.environ.get("MIMI_KNOWLEDGE_HOST", "0.0.0.0")
PORT = int(os.environ.get("MIMI_KNOWLEDGE_PORT", "8000"))
COLLECTION_NAME = "mimi_agriculture_chunks"
MAX_SNIPPET = 220
MAX_ANSWER = 420
EMBED_DIM = 384


STOPWORDS = {
    "the",
    "a",
    "an",
    "and",
    "or",
    "of",
    "for",
    "to",
    "in",
    "on",
    "with",
    "by",
    "is",
    "are",
    "be",
    "at",
    "as",
    "from",
    "how",
    "what",
    "when",
    "where",
    "why",
}


@dataclass
class Document:
    title: str
    source: str
    content: str
    normalized: str
    mtime: float
    size: int


@dataclass
class Chunk:
    title: str
    source: str
    heading: str
    chunk_id: str
    content: str
    normalized: str
    tokens: List[str]


CHROMA_CLIENT = None
CHROMA_COLLECTION = None
DOCUMENTS: List[Document] = []
CHUNKS: List[Chunk] = []


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def tokenize(text: str) -> List[str]:
    base_tokens = re.findall(r"[a-zA-Z0-9_\u4e00-\u9fff]+", text.lower())
    char_tokens = [ch for ch in text if "\u4e00" <= ch <= "\u9fff"]
    tokens: List[str] = []
    for tok in base_tokens + char_tokens:
        if not tok or tok in STOPWORDS:
            continue
        if len(tok) == 1 and not ("\u4e00" <= tok <= "\u9fff"):
            continue
        tokens.append(tok)
    return tokens


def split_paragraphs(text: str) -> List[str]:
    parts = re.split(r"\n\s*\n+", text)
    return [part.strip() for part in parts if part.strip()]


def parse_heading(line: str) -> str:
    return line.lstrip("#").strip()


def stable_hash(token: str) -> Tuple[int, float]:
    digest = hashlib.md5(token.encode("utf-8")).digest()
    idx = int.from_bytes(digest[:4], "little") % EMBED_DIM
    sign = 1.0 if (digest[4] % 2 == 0) else -1.0
    return idx, sign


def build_embedding(text: str) -> List[float]:
    tokens = tokenize(text)
    vec = [0.0] * EMBED_DIM
    if not tokens:
        return vec

    freq: Dict[str, int] = {}
    for token in tokens:
        freq[token] = freq.get(token, 0) + 1

    for token, count in freq.items():
        idx, sign = stable_hash(token)
        weight = 1.0 + math.log1p(count)
        vec[idx] += sign * weight

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [v / norm for v in vec]
    return vec


def load_documents() -> List[Document]:
    docs: List[Document] = []
    for path in KNOWLEDGE_ROOT.rglob("*.md"):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if not text.strip():
            continue

        title = path.stem
        lines = text.splitlines()
        first_line = lines[0].strip() if lines else ""
        if first_line.startswith("#"):
            title = first_line.lstrip("#").strip() or title

        stat = path.stat()
        docs.append(
            Document(
                title=title,
                source=str(path.relative_to(ROOT)).replace("\\", "/"),
                content=text,
                normalized=normalize(text),
                mtime=stat.st_mtime,
                size=stat.st_size,
            )
        )
    docs.sort(key=lambda item: item.source)
    return docs


def chunk_document(doc: Document) -> List[Chunk]:
    lines = doc.content.splitlines()
    current_heading = doc.title
    current_block: List[str] = []
    raw_chunks: List[Tuple[str, str]] = []

    def flush_block() -> None:
        if not current_block:
            return
        block_text = "\n".join(current_block).strip()
        current_block.clear()
        if block_text:
            for para in split_paragraphs(block_text):
                raw_chunks.append((current_heading, para))

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("#"):
            flush_block()
            current_heading = parse_heading(stripped) or doc.title
            continue
        current_block.append(line)
    flush_block()

    chunks: List[Chunk] = []
    for idx, (heading, content) in enumerate(raw_chunks):
        merged = f"{doc.title}\n{heading}\n{content}".strip()
        tokens = tokenize(merged)
        if not tokens:
            continue
        chunks.append(
            Chunk(
                title=doc.title,
                source=doc.source,
                heading=heading,
                chunk_id=f"{doc.source}#chunk-{idx}",
                content=content,
                normalized=normalize(merged),
                tokens=tokens,
            )
        )
    return chunks


def build_manifest(documents: List[Document]) -> List[dict]:
    return [
        {
            "source": doc.source,
            "mtime": doc.mtime,
            "size": doc.size,
        }
        for doc in documents
    ]


def load_manifest() -> dict | None:
    try:
        return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def save_manifest(manifest: List[dict], chunk_count: int) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "manifest": manifest,
        "chunk_count": chunk_count,
        "backend": "chroma",
        "collection": COLLECTION_NAME,
    }
    MANIFEST_PATH.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def ensure_chroma() -> None:
    global CHROMA_CLIENT, CHROMA_COLLECTION
    if CHROMA_CLIENT is not None and CHROMA_COLLECTION is not None:
        return

    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    CHROMA_CLIENT = chromadb.PersistentClient(path=str(CHROMA_DIR))
    CHROMA_COLLECTION = CHROMA_CLIENT.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


def delete_all_from_collection() -> None:
    ensure_chroma()
    existing = CHROMA_COLLECTION.get(include=[])
    ids = existing.get("ids", [])
    if ids:
        CHROMA_COLLECTION.delete(ids=ids)


def rebuild_chroma_collection(chunks: List[Chunk]) -> None:
    ensure_chroma()
    delete_all_from_collection()
    if not chunks:
        return

    batch_size = 64
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        ids = [chunk.chunk_id for chunk in batch]
        docs = [chunk.content for chunk in batch]
        metas = [
            {
                "title": chunk.title,
                "source": chunk.source,
                "heading": chunk.heading,
                "chunk_id": chunk.chunk_id,
                "normalized": chunk.normalized,
            }
            for chunk in batch
        ]
        embeddings = [
            build_embedding(f"{chunk.title}\n{chunk.heading}\n{chunk.content}")
            for chunk in batch
        ]
        CHROMA_COLLECTION.upsert(
            ids=ids,
            documents=docs,
            metadatas=metas,
            embeddings=embeddings,
        )


def sync_index(force_rebuild: bool = False) -> None:
    global DOCUMENTS, CHUNKS
    ensure_chroma()

    documents = load_documents()
    chunks: List[Chunk] = []
    for doc in documents:
        chunks.extend(chunk_document(doc))

    manifest = build_manifest(documents)
    old_manifest = load_manifest()
    current_count = CHROMA_COLLECTION.count()

    needs_rebuild = force_rebuild
    if old_manifest is None:
        needs_rebuild = True
    else:
        if old_manifest.get("manifest") != manifest:
            needs_rebuild = True
        if int(old_manifest.get("chunk_count", -1)) != len(chunks):
            needs_rebuild = True
        if current_count != len(chunks):
            needs_rebuild = True

    if needs_rebuild:
        rebuild_chroma_collection(chunks)
        save_manifest(manifest, len(chunks))

    DOCUMENTS = documents
    CHUNKS = chunks


def highlight_sentence(query_tokens: List[str], text: str) -> str:
    sentences = re.split(r"(?<=[。！？.!?])\s+|\n", text)
    best = ""
    best_score = -1
    for sentence in sentences:
        sentence = sentence.strip(" -\t")
        if not sentence:
            continue
        low = sentence.lower()
        score = 0
        for token in query_tokens:
            if token in low:
                score += 3 if len(token) > 1 else 1
        if score > best_score:
            best_score = score
            best = sentence
    best = best or text.strip()
    return best[:MAX_SNIPPET]


def rerank_score(query_tokens: List[str], meta: dict, document: str, distance: float) -> float:
    similarity = 1.0 - max(distance, 0.0)
    heading = str(meta.get("heading", "")).lower()
    normalized = str(meta.get("normalized", "")).lower()
    score = similarity * 10.0

    for token in query_tokens:
        if token in heading:
            score += 1.3
        if token in normalized:
            score += 0.8
        if token in document.lower():
            score += 0.5

    full_query = normalize(" ".join(query_tokens))
    if full_query and full_query in normalized:
        score += 2.0
    return score


def search(query: str, limit: int) -> List[dict]:
    ensure_chroma()
    query_tokens = tokenize(query)
    if CHROMA_COLLECTION.count() == 0:
        return []

    query_embedding = build_embedding(query)
    raw = CHROMA_COLLECTION.query(
        query_embeddings=[query_embedding],
        n_results=max(limit * 4, 8),
        include=["documents", "metadatas", "distances"],
    )

    docs = raw.get("documents", [[]])[0]
    metas = raw.get("metadatas", [[]])[0]
    distances = raw.get("distances", [[]])[0]

    candidates = []
    for doc, meta, distance in zip(docs, metas, distances):
        if not meta:
            continue
        score = rerank_score(query_tokens, meta, doc or "", float(distance))
        candidates.append((score, meta, doc or "", float(distance)))

    candidates.sort(key=lambda item: (-item[0], item[1].get("source", ""), item[1].get("chunk_id", "")))

    results: List[dict] = []
    seen = set()
    for score, meta, doc, distance in candidates:
        chunk_id = str(meta.get("chunk_id", ""))
        if not chunk_id or chunk_id in seen:
            continue
        seen.add(chunk_id)
        results.append(
            {
                "title": str(meta.get("title", "")),
                "source": str(meta.get("source", "")),
                "heading": str(meta.get("heading", "")),
                "snippet": highlight_sentence(query_tokens, doc),
                "score": round(score, 4),
                "distance": round(distance, 6),
                "chunk_id": chunk_id,
            }
        )
        if len(results) >= limit:
            break
    return results


def synthesize_answer(query: str, results: List[dict]) -> str:
    if not results:
        return ""

    query_tokens = tokenize(query)
    lines: List[str] = []
    seen = set()
    for item in results[:3]:
        snippet = str(item.get("snippet", "")).strip()
        heading = str(item.get("heading", "")).strip()
        source = str(item.get("source", "")).strip()
        if not snippet:
            continue

        low = snippet.lower()
        overlap = sum(1 for token in query_tokens if token in low)
        if overlap == 0 and query_tokens:
            continue

        text = snippet
        if heading and heading != item.get("title", ""):
            text = f"{heading}: {text}"
        if text in seen:
            continue
        seen.add(text)
        lines.append(f"{text} [来源: {source}]")

    answer = "；".join(lines)
    if len(answer) > MAX_ANSWER:
        answer = answer[: MAX_ANSWER - 3] + "..."
    return answer


class Handler(BaseHTTPRequestHandler):
    server_version = "MimiKnowledgeChroma/1.0"

    def _send_json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt: str, *args) -> None:
        return

    def do_GET(self) -> None:
        if self.path in ("/health", "/"):
            self._send_json(
                200,
                {
                    "status": "ok",
                    "backend": "chroma",
                    "documents": len(DOCUMENTS),
                    "chunks": len(CHUNKS),
                    "endpoint": "/query",
                    "persist_dir": str(CHROMA_DIR.relative_to(ROOT)).replace("\\", "/"),
                    "manifest_path": str(MANIFEST_PATH.relative_to(ROOT)).replace("\\", "/"),
                },
            )
            return
        if self.path == "/reload":
            sync_index(force_rebuild=True)
            self._send_json(
                200,
                {
                    "status": "reloaded",
                    "backend": "chroma",
                    "documents": len(DOCUMENTS),
                    "chunks": len(CHUNKS),
                },
            )
            return
        self._send_json(404, {"error": "not_found"})

    def do_POST(self) -> None:
        if self.path != "/query":
            self._send_json(404, {"error": "not_found"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            data = json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            self._send_json(400, {"error": "invalid_json"})
            return

        query = str(data.get("query", "")).strip()
        if not query:
            self._send_json(400, {"error": "missing_query"})
            return

        limit = data.get("limit", data.get("top_k", 5))
        try:
            limit = max(1, min(int(limit), 10))
        except Exception:
            limit = 5

        results = search(query, limit)
        answer = synthesize_answer(query, results)
        self._send_json(
            200,
            {
                "query": query,
                "limit": limit,
                "answer": answer,
                "results": results,
                "documents": len(DOCUMENTS),
                "chunks": len(CHUNKS),
                "backend": "chroma",
            },
        )


def main() -> None:
    sync_index(force_rebuild=False)
    print(f"[knowledge_server] backend: chroma")
    print(f"[knowledge_server] loading from: {KNOWLEDGE_ROOT}")
    print(f"[knowledge_server] documents: {len(DOCUMENTS)}")
    print(f"[knowledge_server] chunks: {len(CHUNKS)}")
    print(f"[knowledge_server] persist_dir: {CHROMA_DIR}")
    print(f"[knowledge_server] manifest: {MANIFEST_PATH}")
    print(f"[knowledge_server] listening on http://{HOST}:{PORT}")
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    server.serve_forever()


if __name__ == "__main__":
    main()
