# 📄 Filename: code-search/app.py
# 🧠 Purpose: Local code index + semantic search using Ollama embeddings + Chroma
# ✨ Key endpoints:
#   POST /index        -> (re)index /workspace (or subdir) into Chroma
#   GET  /search       -> semantic search (+ ext/lang filters)
#   GET  /by-filename  -> glob/regex-style filename filtering
#   GET  /by-class     -> find classes/interfaces by name (+ lang)
#   GET  /similar      -> find chunks similar to a given file/path
#
# 🔐 Privacy: Embeddings are generated via your local Ollama (nomic-embed-text)
# 💾 Storage: Chroma (already in your compose) stores vectors + metadata
# 📚 Notes: On Windows host mounts, re-index via POST /index when files change

# 📄 Filename: code-search/app.py

from fastapi import FastAPI, Query, Body
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import os, re, fnmatch, requests
import chromadb

# --- Config from env ---------------------------------------------------------

CHROMA_HOST = os.getenv("CHROMA_HOST", "chroma")
CHROMA_PORT = int(os.getenv("CHROMA_PORT", "8000"))
OLLAMA_URL  = os.getenv("OLLAMA_URL", "http://ollama:11434")
BASE_PATH   = os.getenv("BASE_PATH", "/workspace")
COLLECTION  = os.getenv("COLLECTION", "codebase")
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")
EMBEDDINGS_URL = os.getenv("EMBEDDINGS_URL", "http://embeddings:80/embed")

# --- Connect Chroma v2 client ------------------------------------------------
client = chromadb.HttpClient(
    host=CHROMA_HOST,
    port=CHROMA_PORT
)
collection = client.get_or_create_collection(COLLECTION)

api = FastAPI(title="Local Code Search", version="1.0.0")


# --- Helpers -----------------------------------------------------------------

EXT_LANG = {
    ".ts": "typescript", ".tsx": "tsx", ".js": "javascript", ".jsx": "jsx",
    ".java": "java", ".kt": "kotlin", ".go": "go",
    ".py": "python", ".rb": "ruby",
    ".cs": "csharp", ".cpp": "cpp", ".cxx": "cpp", ".h": "cpp", ".hpp": "cpp",
    ".rs": "rust", ".php": "php",
    ".html": "html", ".css": "css", ".scss": "scss", ".md": "markdown"
}

CLASS_PATTERNS = {
    "typescript": r'\b(class|interface)\s+([A-Za-z_]\w*)',
    "tsx": r'\b(class|interface)\s+([A-Za-z_]\w*)',
    "javascript": r'\b(class)\s+([A-Za-z_]\w*)',
    "java": r'\b(class|interface|enum)\s+([A-Za-z_]\w*)',
    "kotlin": r'\b(class|interface|object)\s+([A-Za-z_]\w*)',
    "python": r'^\s*class\s+([A-Za-z_]\w*)\b',
    "csharp": r'\b(class|interface|struct|enum)\s+([A-Za-z_]\w*)',
}

def infer_lang(path: str) -> str:
    _, ext = os.path.splitext(path)
    return EXT_LANG.get(ext.lower(), "text")

def extract_classes(lang: str, text: str) -> List[str]:
    pat = CLASS_PATTERNS.get(lang)
    if not pat: return []
    rx = re.compile(pat, re.MULTILINE)
    names = []
    for m in rx.finditer(text):
        # python pattern captures only name, others capture kind + name
        if lang == "python":
            names.append(m.group(1))
        else:
            names.append(m.group(2))
    return list(sorted(set(names)))

def chunk_text(s: str, chunk_size: int = 1200, overlap: int = 200) -> List[str]:
    if len(s) <= chunk_size: return [s]
    chunks = []
    start = 0
    while start < len(s):
        end = start + chunk_size
        chunks.append(s[start:end])
        if end >= len(s): break
        start = end - overlap
        if start < 0: start = 0
    return chunks

EMBEDDINGS_URL = os.getenv("EMBEDDINGS_URL", "http://embeddings:80/embed")

EMBEDDINGS_URL = os.getenv("EMBEDDINGS_URL", "http://embeddings:80/embed")

def embed(texts: List[str]) -> List[List[float]]:
    r = requests.post(
        EMBEDDINGS_URL,
        json={"inputs": texts},
        timeout=120
    )
    r.raise_for_status()
    data = r.json()
    if isinstance(data, dict) and "embeddings" in data:
        return data["embeddings"]
    if isinstance(data, list):
        return data
    raise RuntimeError(f"Unexpected embeddings response: {data}")

# --- Schemas -----------------------------------------------------------------

class IndexRequest(BaseModel):
    path: Optional[str] = None        # defaults to BASE_PATH
    glob: Optional[str] = None        # e.g., "**/*.ts"
    reset: bool = False               # drop and recreate collection
    exts: Optional[List[str]] = None  # filter by extensions

class SearchResponse(BaseModel):
    filename: str
    path: str
    lang: str
    classes: List[str]
    snippet: str
    distance: float

# --- API ---------------------------------------------------------------------

@api.post("/index")
def index_codebase(req: IndexRequest):
    """
    (Re)index files from BASE_PATH or given subdir.
    # ADDED: supports filtering via glob or extension list.
    """
    root = req.path or BASE_PATH
    if req.reset:
        try:
            client.delete_collection(COLLECTION)
        except Exception:
            pass
        global collection
        collection = client.get_or_create_collection(COLLECTION)

    to_index = []
    for dirpath, _, files in os.walk(root):
        for f in files:
            full = os.path.join(dirpath, f)
            _, ext = os.path.splitext(full)
            if req.exts and ext.lower() not in [e.lower() for e in req.exts]:
                continue
            if req.glob and not fnmatch.fnmatch(full, os.path.join(root, req.glob).replace("\\","/")):
                continue
            # small size cap to avoid binary files
            try:
                if os.path.getsize(full) > 2 * 1024 * 1024:  # 2MB
                    continue
            except OSError:
                continue
            to_index.append(full)

    indexed = 0
    for path in to_index:
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as fh:
                text = fh.read()
        except Exception:
            continue
        lang = infer_lang(path)
        classes = extract_classes(lang, text)
        chunks = chunk_text(text)
        # Embeddings in batches
        embs = embed(chunks)
        ids = [f"{path}::chunk:{i}" for i in range(len(chunks))]
        metas = []
        for i in range(len(chunks)):
            metas.append({
                "path": path,
                "filename": os.path.basename(path),
                "lang": lang,
                "ext": os.path.splitext(path)[1],
                # ✅ FIX: flatten lists into string or None
                "classes": ",".join(classes) if classes else None,
                "chunk": str(i)   # ensure primitive type, no int arrays
            })

        collection.upsert(documents=chunks, embeddings=embs, metadatas=metas, ids=ids)
        indexed += 1

    return {"ok": True, "indexed_files": indexed, "collection": COLLECTION, "root": root}

@api.get("/search", response_model=List[SearchResponse])
def search(q: str = Query(..., description="semantic text to search"),
           limit: int = 20,
           exts: Optional[str] = None,
           lang: Optional[str] = None,
           classname: Optional[str] = None):
    """
    Semantic search with optional filters:
    - ?exts=tsx,ts,java
    - &lang=typescript
    - &classname=OrderService
    """
    filters: Dict[str, Any] = {}
    if exts:
        filters["ext"] = {"$in": [("." + e if not e.startswith(".") else e).lower() for e in exts.split(",")]}
    if lang:
        filters["lang"] = {"$eq": lang}
    if classname:
        # match any doc whose classes list contains the name
        filters["classes"] = {"$contains": classname}

    res = collection.query(query_texts=[q], n_results=limit, where=filters or None)
    out = []
    for doc, meta, dist in zip(res.get("documents", [[]])[0], res.get("metadatas", [[]])[0], res.get("distances", [[]])[0]):
        out.append(SearchResponse(
            filename=meta["filename"],
            path=meta["path"],
            lang=meta.get("lang", "text"),
            classes=meta.get("classes", []),
            snippet=doc[:600],
            distance=float(dist)
        ))
    return out

@api.get("/by-filename", response_model=List[SearchResponse])
def search_by_filename(pattern: str, limit: int = 50):
    """
    Filename glob/substring filter without embeddings.
    """
    res = collection.get(where={"filename": {"$contains": pattern}})
    items = []
    for doc, meta in zip(res.get("documents", []), res.get("metadatas", [])):
        items.append(SearchResponse(
            filename=meta["filename"],
            path=meta["path"],
            lang=meta.get("lang","text"),
            classes=meta.get("classes", []),
            snippet=doc[:600],
            distance=0.0
        ))
        if len(items) >= limit: break
    return items

@api.get("/by-class", response_model=List[SearchResponse])
def search_by_class(name: str, lang: Optional[str] = None, limit: int = 50):
    """
    Find where a class/interface exists by name.
    """
    where = {"classes": {"$contains": name}}
    if lang:
        where["lang"] = {"$eq": lang}
    res = collection.get(where=where)
    items = []
    for doc, meta in zip(res.get("documents", []), res.get("metadatas", [])):
        items.append(SearchResponse(
            filename=meta["filename"],
            path=meta["path"],
            lang=meta.get("lang","text"),
            classes=meta.get("classes", []),
            snippet=doc[:600],
            distance=0.0
        ))
        if len(items) >= limit: break
    return items

class SimilarReq(BaseModel):
    path: str
    top_k: int = 10

@api.post("/similar", response_model=List[SearchResponse])
def similar(req: SimilarReq):
    """
    Return chunks semantically closest to a given file (by path).
    """
    path = req.path
    docs = collection.get(where={"path": {"$eq": path}})
    if not docs.get("documents"):
        return []
    # embed the concatenation of first N chunks to represent the file
    join_first = "\n".join(docs["documents"][: min(5, len(docs["documents"]))])
    v = embed([join_first])[0]
    res = collection.query(query_embeddings=[v], n_results=req.top_k)
    out = []
    for doc, meta, dist in zip(res.get("documents", [[]])[0], res.get("metadatas", [[]])[0], res.get("distances", [[]])[0]):
        out.append(SearchResponse(
            filename=meta["filename"], path=meta["path"], lang=meta.get("lang","text"),
            classes=meta.get("classes", []), snippet=doc[:600], distance=float(dist)
        ))
    return out
