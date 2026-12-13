import os, re, json, sqlite3, uuid, time
from datetime import datetime, timedelta, timezone
from jose import jwt, JWTError
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends
from fastapi.responses import FileResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import EmailStr
from pathlib import Path
from typing import Optional, List
import fitz
import numpy as np
from dotenv import load_dotenv
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sentence_transformers import SentenceTransformer

load_dotenv()
BASE = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("DATABASE_PATH", str(BASE / "data" / "askmypdf.sqlite3")))
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(BASE / "data" / "uploads")))
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "30"))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="AskMyPDF API", version="1.0.0", description="Bilingual PDF RAG question-answering service")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"]
)
_embedder = None
# AUTHENTICATION SETTINGS
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(
    os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60")
)

if not JWT_SECRET_KEY:
    raise RuntimeError("JWT_SECRET_KEY .env dosyasında tanımlı değil.")

password_hasher = PasswordHasher()
security = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    try:
        return password_hasher.verify(hashed_password, password)
    except VerifyMismatchError:
        return False



def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def create_access_token(user_id: str):
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": user_id,
        "exp": expire
    }

    return jwt.encode(
        payload,
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Giriş yapmanız gerekiyor."
        )

    token = credentials.credentials

    try:
        payload = jwt.decode(
            token,
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM]
        )

        user_id = payload.get("sub")

        if not user_id:
            raise HTTPException(
                status_code=401,
                detail="Geçersiz oturum."
            )

    except JWTError:
        raise HTTPException(
            status_code=401,
            detail="Oturum geçersiz veya süresi dolmuş."
        )

    with db() as c:
        user = c.execute(
            "SELECT id, email, created_at FROM users WHERE id = ?",
            (user_id,)
        ).fetchone()

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Kullanıcı bulunamadı."
        )

    return dict(user)


def init_db():
    with db() as c:

        c.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                stored_path TEXT NOT NULL,
                pages INTEGER NOT NULL,
                chunks INTEGER NOT NULL,
                uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP,
                user_id TEXT
            )
        """)

        columns = [
            row["name"]
            for row in c.execute(
                "PRAGMA table_info(documents)"
            ).fetchall()
        ]

        if "user_id" not in columns:
            c.execute(
                "ALTER TABLE documents ADD COLUMN user_id TEXT"
            )

        c.execute("""
            CREATE TABLE IF NOT EXISTS chunks (
                id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                document_name TEXT NOT NULL,
                page INTEGER NOT NULL,
                text TEXT NOT NULL,
                embedding BLOB NOT NULL,
                FOREIGN KEY(document_id)
                    REFERENCES documents(id) ON DELETE CASCADE
            )
        """)

        c.execute("""
            CREATE INDEX IF NOT EXISTS idx_chunks_document
            ON chunks(document_id)
        """)

        c.execute("""
            CREATE INDEX IF NOT EXISTS idx_documents_user
            ON documents(user_id)
        """)


init_db()

def embedder():
    global _embedder
    if _embedder is None:
        name = os.getenv("EMBEDDING_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
        _embedder = SentenceTransformer(name)
    return _embedder

def split_text(text: str, size=950, overlap=150):
    text = re.sub(r"\s+", " ", text).strip()
    if not text: return []
    parts, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        piece = text[start:end].strip()
        if piece: parts.append(piece)
        if end == len(text): break
        start = max(end - overlap, start + 1)
    return parts

def vector_blob(vec):
    return np.asarray(vec, dtype=np.float32).tobytes()

def cosine_search(question, user_id, document_ids=None, top_k=5):
    qv = embedder().encode(
        [question],
        normalize_embeddings=True
    )[0].astype(np.float32)

    sql = """
        SELECT
            ch.id,
            ch.document_id,
            ch.document_name,
            ch.page,
            ch.text,
            ch.embedding
        FROM chunks ch
        INNER JOIN documents d
            ON ch.document_id = d.id
        WHERE d.user_id = ?
    """

    params = [user_id]

    if document_ids:
        sql += (
            " AND ch.document_id IN ("
            + ",".join("?" for _ in document_ids)
            + ")"
        )
        params.extend(document_ids)

    with db() as c:
        rows = c.execute(sql, params).fetchall()

    if not rows:
        return []

    matrix = np.vstack([
        np.frombuffer(r["embedding"], dtype=np.float32)
        for r in rows
    ])

    scores = matrix @ qv
    order = np.argsort(scores)[::-1][:max(1, min(top_k, 10))]

    return [{
        "chunk_id": rows[int(i)]["id"],
        "document_id": rows[int(i)]["document_id"],
        "document": rows[int(i)]["document_name"],
        "page": rows[int(i)]["page"],
        "text": rows[int(i)]["text"],
        "score": round(float(scores[int(i)]), 4)
    } for i in order]

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    document_ids: Optional[List[str]] = None
    top_k: int = Field(default=5, ge=1, le=10)


class EvalRequest(BaseModel):
    top_k: int = Field(default=5, ge=1, le=10)

@app.get("/api/health")

@app.post("/api/auth/register")
def register(body: RegisterRequest):
    email = body.email.lower().strip()

    with db() as c:
        existing = c.execute(
            "SELECT id FROM users WHERE email = ?",
            (email,)
        ).fetchone()

        if existing:
            raise HTTPException(
                status_code=409,
                detail="Bu e-posta adresi zaten kayıtlı."
            )

        user_id = str(uuid.uuid4())
        hashed = hash_password(body.password)

        c.execute(
            """
            INSERT INTO users (id, email, password_hash)
            VALUES (?, ?, ?)
            """,
            (user_id, email, hashed)
        )

    token = create_access_token(user_id)

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user_id,
            "email": email
        }
    }


@app.post("/api/auth/login")
def login(body: LoginRequest):
    email = body.email.lower().strip()

    with db() as c:
        user = c.execute(
            "SELECT * FROM users WHERE email = ?",
            (email,)
        ).fetchone()

    if not user or not verify_password(
        body.password,
        user["password_hash"]
    ):
        raise HTTPException(
            status_code=401,
            detail="E-posta veya şifre hatalı."
        )

    token = create_access_token(user["id"])

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user["id"],
            "email": user["email"]
        }
    }


@app.get("/api/auth/me")
def get_me(current_user: dict = Depends(get_current_user)):
    return current_user
def health():
    return {"status": "ok"}



@app.get("/api/documents")
def list_documents(
    current_user: dict = Depends(get_current_user)
):
    with db() as c:
        rows = c.execute(
            """
            SELECT id, name, pages, chunks, uploaded_at
            FROM documents
            WHERE user_id = ?
            ORDER BY uploaded_at DESC
            """,
            (current_user["id"],)
        ).fetchall()

    return [dict(r) for r in rows]

@app.get("/api/stats")


def stats(
    current_user: dict = Depends(get_current_user)
):
    with db() as c:
        d = c.execute(
            "SELECT COUNT(*) FROM documents WHERE user_id = ?",
            (current_user["id"],)
        ).fetchone()[0]

        ch = c.execute(
            """
            SELECT COUNT(*)
            FROM chunks ch
            INNER JOIN documents d ON ch.document_id = d.id
            WHERE d.user_id = ?
            """,
            (current_user["id"],)
        ).fetchone()[0]

        pages = c.execute(
            "SELECT COALESCE(SUM(pages),0) FROM documents WHERE user_id = ?",
            (current_user["id"],)
        ).fetchone()[0]

    return {
        "documents": d,
        "chunks": ch,
        "pages": pages,
        "retrieval": "Multilingual semantic search",
        "generation": "OpenAI API" if os.getenv("OPENAI_API_KEY") else "Evidence-only fallback"
    }

@app.post("/api/upload")

async def upload_pdfs(
    files: List[UploadFile] = File(...),
    current_user: dict = Depends(get_current_user)
):
    if not files: raise HTTPException(400, "En az bir PDF seçin.")
    results, warnings = [], []
    for f in files:
        name = Path(f.filename or "document.pdf").name
        if not name.lower().endswith(".pdf"):
            raise HTTPException(400, f"{name}: yalnızca PDF kabul edilir.")
        raw = await f.read()
        if len(raw) > MAX_UPLOAD_MB * 1024 * 1024:
            raise HTTPException(413, f"{name}: dosya boyutu {MAX_UPLOAD_MB} MB sınırını aşıyor.")
        if not raw: raise HTTPException(400, f"{name}: dosya boş.")
        try: pdf = fitz.open(stream=raw, filetype="pdf")
        except Exception: raise HTTPException(400, f"{name}: PDF okunamadı.")
        doc_id = str(uuid.uuid4())
        safe_path = UPLOAD_DIR / f"{doc_id}.pdf"
        safe_path.write_bytes(raw)
        rows, no_text_pages = [], []
        for page_no, page in enumerate(pdf, start=1):
            extracted = page.get_text("text")
            if not extracted.strip():
                no_text_pages.append(page_no)
            for part in split_text(extracted):
                rows.append((str(uuid.uuid4()), doc_id, name, page_no, part))
        page_count = len(pdf); pdf.close()
        if not rows:
            safe_path.unlink(missing_ok=True)
            warnings.append(f"{name}: metin çıkarılamadı. Bu dosya taranmış PDF olabilir; OCR gerekir.")
            continue
        vectors = embedder().encode([r[4] for r in rows], normalize_embeddings=True, show_progress_bar=False)
        with db() as c:
            c.execute(
    """
    INSERT INTO documents(
        id, name, stored_path, pages, chunks, user_id
    )
    VALUES(?,?,?,?,?,?)
    """,
    (
        doc_id,
        name,
        str(safe_path),
        page_count,
        len(rows),
        current_user["id"]
    )
)
            c.executemany("INSERT INTO chunks(id,document_id,document_name,page,text,embedding) VALUES(?,?,?,?,?,?)",
                          [(r[0], r[1], r[2], r[3], r[4], vector_blob(v)) for r, v in zip(rows, vectors)])
        results.append({"id": doc_id, "name": name, "pages": page_count, "chunks": len(rows), "no_text_pages": no_text_pages})
    return {"documents": results, "warnings": warnings, "message": f"{len(results)} PDF işlendi."}

@app.get("/api/documents/{document_id}/preview")
def preview_document(
    document_id: str,
    current_user: dict = Depends(get_current_user)
):
    with db() as c:
        row = c.execute(
            "SELECT stored_path, name FROM documents WHERE id=? AND user_id=?",
            (document_id, current_user["id"])
        ).fetchone()

    if not row:
        raise HTTPException(404, "Belge bulunamadı.")

    file_path = Path(row["stored_path"])

    if not file_path.is_file():
        raise HTTPException(404, "PDF dosyası bulunamadı.")

    return FileResponse(
        path=file_path,
        media_type="application/pdf",
        filename=row["name"]
    )
@app.delete("/api/documents/{document_id}")
def delete_document(
    document_id: str,
    current_user: dict = Depends(get_current_user)
):
    with db() as c:
        row = c.execute(
            "SELECT stored_path FROM documents WHERE id=? AND user_id=?",
            (document_id, current_user["id"])
        ).fetchone()

        if not row:
            raise HTTPException(404, "Belge bulunamadı.")

        c.execute(
            "DELETE FROM chunks WHERE document_id=?",
            (document_id,)
        )

        c.execute(
            "DELETE FROM documents WHERE id=? AND user_id=?",
            (document_id, current_user["id"])
        )

    try:
        Path(row["stored_path"]).unlink(missing_ok=True)
    except OSError as e:
        print(f"PDF dosyası silinemedi: {e}")

    return {"message": "Belge ve ilişkili parçaları silindi."}
@app.post("/api/ask")
def ask(
    body: AskRequest,
    current_user: dict = Depends(get_current_user)
):
    start = time.perf_counter()

    with db() as c:
        total = c.execute(
            "SELECT COUNT(*) FROM documents WHERE user_id = ?",
            (current_user["id"],)
        ).fetchone()[0]

    if total == 0:
        raise HTTPException(
            400,
            "Önce en az bir PDF yükleyin."
        )

    sources = cosine_search(
        body.question,
        current_user["id"],
        body.document_ids,
        body.top_k
    )

    if not sources:
        raise HTTPException(
            404,
            "Seçilen belgelerde aranabilir içerik bulunamadı."
        )

    context = "\n\n".join(
        f"[{s['document']}, sayfa {s['page']}]\n{s['text']}"
        for s in sources
    )

    answer, mode = "", "evidence_only"
    key = os.getenv("OPENAI_API_KEY")
    print("OPENAI KEY OK:", bool(key))

    if key:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=key)
            response = client.chat.completions.create(
                model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                temperature=0.1,
                messages=[
                    {
                        "role": "system",
                        "content":
                        "You are AskMyPDF, a careful bilingual document assistant. Answer in the same language as the question. "
                        "Use ONLY the supplied PDF excerpts. If they do not support an answer, clearly say the documents do not provide enough information. "
                        "Do not invent facts. Cite each factual claim using [document name, p. X]."
                    },
                    {
                        "role": "user",
                        "content": f"Question:\n{body.question}\n\nRetrieved PDF excerpts:\n{context}"
                    }
                ]
            )
            answer = response.choices[0].message.content or ""
            mode = "rag_llm"

        except Exception as e:
            answer = (
                f"LLM servisine ulaşılamadı ({type(e).__name__}). "
                "En ilgili kaynak bölümü aşağıda gösteriliyor.\n\n"
                + sources[0]["text"]
            )

    if not answer:
        answer = (
            "LLM API anahtarı yapılandırılmadı. Bu nedenle otomatik üretilmiş bir cevap yerine "
            "en ilgili belge bölümünü kanıt olarak sunuyorum:\n\n"
            + sources[0]["text"]
        )

    elapsed = round((time.perf_counter() - start) * 1000, 1)

    return {
        "answer": answer,
        "sources": sources,
        "mode": mode,
        "latency_ms": elapsed
    }


def keyword_rank(question, candidates, top_k):
    terms = set(re.findall(r"\w+", question.lower()))
    scored = []
    for item in candidates:
        words = set(re.findall(r"\w+", item["text"].lower()))
        score = len(terms & words) / max(1, len(terms))
        scored.append((score, item))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [{**item, "keyword_score": round(score, 4)} for score, item in scored[:top_k]]

def evaluate_cases(cases, top_k, user_id):
    semantic_hits, keyword_hits, reciprocal_ranks, precisions, latencies, answer_coverages = [], [], [], [], [], []
    details = []

    with db() as c:
        rows = c.execute(
            """
            SELECT
                ch.id, ch.document_id, ch.document_name,
                ch.page, ch.text, ch.embedding
            FROM chunks ch
            INNER JOIN documents d ON ch.document_id = d.id
            WHERE d.user_id = ?
            """,
            (user_id,)
        ).fetchall()

    all_chunks = [
        {
            "chunk_id": r["id"],
            "document_id": r["document_id"],
            "document": r["document_name"],
            "page": r["page"],
            "text": r["text"],
            "embedding": r["embedding"]
        }
        for r in rows
    ]

    if not all_chunks:
        raise HTTPException(400, "Değerlendirme için önce PDF yükleyin.")

    for case in cases:
        t0 = time.perf_counter()

        sem = cosine_search(case.question, user_id, None, top_k)

        latencies.append((time.perf_counter() - t0) * 1000)

        def relevant(x):
            doc_ok = not case.expected_document or case.expected_document.lower() in x["document"].lower()
            page_ok = case.expected_page is None or int(case.expected_page) == int(x["page"])
            return doc_ok and page_ok

        sem_flags = [relevant(x) for x in sem]
        semantic_hits.append(1 if any(sem_flags) else 0)
        precisions.append(sum(sem_flags) / top_k)

        rank = next((i + 1 for i, v in enumerate(sem_flags) if v), None)
        reciprocal_ranks.append(1 / rank if rank else 0)

        baseline = keyword_rank(case.question, all_chunks, top_k)
        kw_hit = any(relevant(x) for x in baseline)
        keyword_hits.append(1 if kw_hit else 0)

        answer_cov = None

        if case.expected_answer:
            retrieved_text = " ".join(x["text"] for x in sem).lower()
            expected_terms = set(re.findall(r"\w+", case.expected_answer.lower()))
            answer_cov = len(
                expected_terms & set(re.findall(r"\w+", retrieved_text))
            ) / max(1, len(expected_terms))
            answer_coverages.append(answer_cov)

        details.append({
            "question": case.question,
            "semantic_hit": bool(sem_flags and any(sem_flags)),
            "keyword_hit": bool(kw_hit),
            "semantic_top": [
                {
                    "document": x["document"],
                    "page": x["page"],
                    "score": x["score"]
                }
                for x in sem
            ],
            "answer_keyword_coverage": round(answer_cov, 3) if answer_cov is not None else None
        })

    n = max(1, len(cases))

    return {
        "total_questions": len(cases),
        "semantic_hit_at_k": round(sum(semantic_hits) / n, 3),
        "keyword_hit_at_k": round(sum(keyword_hits) / n, 3),
        "precision_at_k": round(sum(precisions) / n, 3),
        "mrr": round(sum(reciprocal_ranks) / n, 3),
        "average_retrieval_latency_ms": round(sum(latencies) / n, 1),
        "average_answer_keyword_coverage": round(sum(answer_coverages) / len(answer_coverages), 3) if answer_coverages else None,
        "top_k": top_k,
        "details": details,
        "metric_note": "Hit@K, Precision@K and MRR use expected document/page labels. Answer keyword coverage is a lexical proxy, not a human faithfulness score."
    }

@app.post("/api/evaluate")

def evaluate(
    body: EvalRequest,
    current_user: dict = Depends(get_current_user)
):
    if body.cases is None:
        path = BASE / "evaluation" / "questions.json"

        if not path.exists():
            raise HTTPException(
                404,
                "Değerlendirme soru dosyası bulunamadı."
            )

        raw = json.loads(path.read_text(encoding="utf-8"))
        cases = [EvalCase(**x) for x in raw]

    else:
        cases = body.cases

    if not cases:
        raise HTTPException(400, "En az bir test sorusu gerekli.")

    report = evaluate_cases(
        cases,
        body.top_k,
        current_user["id"]
    )

    return report
