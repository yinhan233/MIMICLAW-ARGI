#!/usr/bin/env python3
"""
MimiClaw Agriculture Knowledge + LLM Proxy Server.
Features:
- RAG knowledge base with ChromaDB
- OpenAI-compatible /v1/chat/completions proxy endpoint
- RAG context injection into LLM system prompt
- Web-configurable DeepSeek API key
"""
from __future__ import annotations
import hashlib
import json
import math
import os
import re
import urllib.request
import urllib.error
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Dict, List, Tuple
import chromadb

ROOT = Path(__file__).resolve().parent
KNOWLEDGE_ROOT = ROOT / "config" / "agriculture"
DATA_DIR = ROOT / "data"
CHROMA_DIR = DATA_DIR / "chroma_db"
MANIFEST_PATH = DATA_DIR / "knowledge_manifest.json"
HOST = os.environ.get("MIMI_KNOWLEDGE_HOST", "0.0.0.0")
PORT = int(os.environ.get("MIMI_KNOWLEDGE_PORT", "8000"))
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_API_URL = "https://api.deepseek.com/chat/completions"
DEEPSEEK_MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-v4-flash")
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
    if not KNOWLEDGE_ROOT.exists():
        return docs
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
        {"source": doc.source, "mtime": doc.mtime, "size": doc.size}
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
            ids=ids, documents=docs, metadatas=metas, embeddings=embeddings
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


def rerank_score(
    query_tokens: List[str], meta: dict, document: str, distance: float
) -> float:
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
    candidates.sort(
        key=lambda item: (
            -item[0],
            item[1].get("source", ""),
            item[1].get("chunk_id", ""),
        )
    )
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


def build_rag_context(query: str) -> str:
    results = search(query, limit=5)
    if not results:
        return ""
    lines = []
    for i, item in enumerate(results):
        snippet = str(item.get("snippet", "")).strip()
        heading = str(item.get("heading", "")).strip()
        source = str(item.get("source", "")).strip()
        title = str(item.get("title", "")).strip()
        if not snippet:
            continue
        block = f"[{i+1}] {title}"
        if heading and heading != title:
            block += f" - {heading}"
        block += f"\n{snippet}"
        if source:
            block += f"\n(来源: {source})"
        lines.append(block)
    return "\n\n".join(lines)


def extract_user_query(messages: list) -> str:
    for msg in reversed(messages):
        if msg.get("role") == "user":
            content = msg.get("content", "")
            if isinstance(content, str) and content.strip():
                return content.strip()
    return ""


def forward_to_deepseek(request_body: dict) -> dict:
    if not DEEPSEEK_API_KEY:
        raise ValueError("DEEPSEEK_API_KEY not configured")
    post_data = json.dumps(request_body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        DEEPSEEK_API_URL,
        data=post_data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            status = resp.status
            result = json.loads(resp.read().decode("utf-8"))
            print(
                f"[llm_proxy] DeepSeek response status: {status}, "
                f"content_len={len(json.dumps(result))}"
            )
            return result
    except urllib.error.HTTPError as e:
        error_body = e.read().decode("utf-8", errors="replace") if e.fp else ""
        raise RuntimeError(f"DeepSeek API error {e.code}: {error_body}") from e


class Handler(BaseHTTPRequestHandler):
    server_version = "MimiKnowledgeChroma/2.0"

    def _send_json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8") or "{}")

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
                    "llm_proxy": "/v1/chat/completions",
                    "deepseek_configured": bool(DEEPSEEK_API_KEY),
                    "persist_dir": str(CHROMA_DIR.relative_to(ROOT)).replace("\\", "/"),
                },
            )
            return

        if self.path == "/reload":
            sync_index(force_rebuild=True)
            self._send_json(
                200,
                {
                    "status": "reloaded",
                    "documents": len(DOCUMENTS),
                    "chunks": len(CHUNKS),
                },
            )
            return

        if self.path == "/settings":
            try:
                html_path = ROOT / "settings.html"
                html_text = html_path.read_text(encoding="utf-8")
                body = html_text.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except OSError:
                self._send_json(500, {"error": "settings.html not found"})
            return

        self._send_json(404, {"error": "not_found"})

    def do_POST(self) -> None:
        if self.path == "/query":
            self._handle_query()
        elif self.path == "/v1/chat/completions":
            self._handle_llm_proxy()
        elif self.path == "/set_api_key":
            self._handle_set_api_key()
        else:
            self._send_json(404, {"error": "not_found"})

    def _handle_query(self) -> None:
        try:
            data = self._read_body()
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

    def _handle_llm_proxy(self) -> None:
        global DEEPSEEK_API_KEY
        try:
            data = self._read_body()
        except Exception:
            self._send_json(400, {"error": "invalid_json"})
            return

        if not DEEPSEEK_API_KEY:
            self._send_json(
                503,
                {
                    "error": "deepseek_api_key_not_configured",
                    "message": "Use POST /set_api_key to configure DEEPSEEK_API_KEY",
                },
            )
            return

        messages = data.get("messages", [])
        if not messages:
            self._send_json(400, {"error": "missing_messages"})
            return

        user_query = extract_user_query(messages)
        rag_context = build_rag_context(user_query) if user_query else ""

        # 1. 严格处理 system message 和 assistant 历史消息
        original_systems = []
        new_messages = []
        for msg in messages:
            if msg.get("role") == "system":
                original_systems.append(str(msg.get("content", "")))
            else:
                # 【核心修复】：为 DeepSeek V4 补全 assistant 历史消息的强制字段
                if msg.get("role") == "assistant":
                    if "reasoning_content" not in msg:
                        msg["reasoning_content"] = ""
                new_messages.append(msg)

        original_system_text = "\n".join(original_systems)

        if rag_context:
            rag_block = (
                "\n\n<agriculture_knowledge>\n"
                "以下是从本地农业知识库中检索到的相关信息，请优先参考这些内容回答用户问题：\n\n"
                f"{rag_context}\n"
                "</agriculture_knowledge>\n\n"
                "注意：如果知识库内容与用户问题不相关或信息不足，请基于你的通用知识回答，"
                "但必须在回答开头注明「以下回答来自通用知识，非农业知识库」。"
            )
            final_system = (
                original_system_text + rag_block if original_system_text else rag_block
            )
        else:
            final_system = original_system_text

        # 将组装好的 system 插入到绝对首位
        if final_system:
            new_messages.insert(0, {"role": "system", "content": final_system})

        # 2. 严格的数据类型转换 (防止 ESP32 传过来的是字符串)
        try:
            max_tokens = int(
                data.get("max_tokens", data.get("max_completion_tokens", 4096))
            )
        except ValueError:
            max_tokens = 4096

        request_body = {
            "model": DEEPSEEK_MODEL,
            "messages": new_messages,
            "max_tokens": max_tokens,
            "stream": False,
            # "extra_body": {"thinking": {"type": "enabled"}}
        }

        # 仅当存在时才透传，并强制转换类型
        if "temperature" in data:
            try:
                request_body["temperature"] = float(data["temperature"])
            except ValueError:
                pass

        if "tools" in data:
            request_body["tools"] = data["tools"]
        if "tool_choice" in data:
            request_body["tool_choice"] = data["tool_choice"]

        print(f"[llm_proxy] 转发至 DeepSeek V4 | model: {DEEPSEEK_MODEL}")
        print(f"[llm_proxy] user_query: {user_query[:80]}...")
        print(
            f"[llm_proxy] rag_context: {len(rag_context)} chars, {'命中' if rag_context else '未命中'}"
        )

        try:
            result = forward_to_deepseek(request_body)
            print(
                f"[llm_proxy] DeepSeek OK | is_tool_use={'tool_use' in str(result)[:200] or 'tool_calls' in str(result)[:200]} "
                f"| response_size={len(json.dumps(result))}"
            )
            # 兼容性处理：防止上游返回错误但 HTTP 状态码为 200 的情况
            if "error" in result:
                print(f"[llm_proxy] DeepSeek API 业务报错: {result['error']}")
                self._send_json(502, {"error": result["error"]})
                return

            self._send_json(200, result)
        except ValueError as e:
            self._send_json(503, {"error": str(e)})
        except RuntimeError as e:
            print(f"[llm_proxy] DeepSeek 网络或协议报错: {str(e)}")
            self._send_json(502, {"error": str(e)})
        except Exception as e:
            print(f"[llm_proxy] 内部未知错误: {str(e)}")
            self._send_json(500, {"error": f"internal_error: {str(e)}"})

    def _handle_set_api_key(self) -> None:
        global DEEPSEEK_API_KEY
        try:
            data = self._read_body()
        except Exception:
            self._send_json(400, {"error": "invalid_json"})
            return
        api_key = str(data.get("api_key", "")).strip()
        if not api_key:
            self._send_json(400, {"error": "missing_api_key"})
            return
        DEEPSEEK_API_KEY = api_key
        if "model" in data and data["model"]:
            global DEEPSEEK_MODEL
            DEEPSEEK_MODEL = str(data["model"]).strip()
        key_file = ROOT / ".deepseek_key"
        try:
            key_file.write_text(DEEPSEEK_API_KEY, encoding="utf-8")
        except OSError:
            pass
        self._send_json(
            200,
            {
                "status": "ok",
                "message": "API key saved",
                "model": DEEPSEEK_MODEL,
            },
        )


def load_saved_api_key() -> str:
    key_file = ROOT / ".deepseek_key"
    try:
        key = key_file.read_text(encoding="utf-8").strip()
        if key:
            return key
    except OSError:
        pass
    return ""


def main() -> None:
    global DEEPSEEK_API_KEY
    if not DEEPSEEK_API_KEY:
        saved_key = load_saved_api_key()
        if saved_key:
            DEEPSEEK_API_KEY = saved_key
    sync_index(force_rebuild=False)
    print(f"[knowledge_server] backend: chroma")
    print(f"[knowledge_server] knowledge_root: {KNOWLEDGE_ROOT}")
    print(f"[knowledge_server] documents: {len(DOCUMENTS)}")
    print(f"[knowledge_server] chunks: {len(CHUNKS)}")
    print(f"[knowledge_server] deepseek_configured: {bool(DEEPSEEK_API_KEY)}")
    print(f"[knowledge_server] model: {DEEPSEEK_MODEL}")
    print(f"[knowledge_server] listening on http://{HOST}:{PORT}")
    print(
        f"[knowledge_server] endpoints: /health /query /reload /v1/chat/completions /set_api_key"
    )
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    server.serve_forever()


if __name__ == "__main__":
    main()
