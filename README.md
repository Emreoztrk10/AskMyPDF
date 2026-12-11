# AskMyPDF — Bilingual RAG PDF Assistant

A full-stack graduation-project prototype for asking questions about one or more PDF documents in Turkish or English, with page-level citations and a built-in RAG-vs-keyword evaluation workflow.

## Architecture
- **Frontend:** React + Vite
- **REST API:** Python + FastAPI
- **PDF extraction:** PyMuPDF
- **Embeddings:** multilingual Sentence Transformers (`paraphrase-multilingual-MiniLM-L12-v2`)
- **Vector retrieval:** cosine similarity over normalized embeddings (persisted in SQLite)
- **Generation:** OpenAI API, optional; without a key the app returns a transparent evidence-only excerpt
- **Persistence:** SQLite database and uploaded PDF files

## Requirements
- Python 3.10+
- Node.js 18+
- Internet access on first backend start to download the embedding model
- Optional OpenAI API key for generated answers

## Run

### Backend
```bash
cd backend
python -m venv .venv
# macOS/Linux
source .venv/bin/activate
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
pip install -r requirements.txt
cp .env.example .env
# Add OPENAI_API_KEY to .env if available
uvicorn main:app --reload --port 8000
```

### Frontend (new terminal)
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173.

## Evaluation
The project includes a small editable gold-question set at `backend/evaluation/questions.json`.
With the API running:
```bash
cd backend
python evaluate.py
```
The report is written to `backend/evaluation/latest_report.json`. The evaluation compares semantic retrieval with a simple keyword baseline and reports Hit@K, Precision@K, Reciprocal Rank, answer keyword coverage, and latency. For a meaningful academic result, replace the sample questions with questions whose expected document and page are known.

## Important prototype limitations
- The default vector index is a compact SQLite-backed prototype, not a distributed vector database.
- Scanned/image-only PDFs need OCR; this version detects pages with no extractable text and reports them. OCR can be added with Tesseract.
- The evaluation set is only a template. Reported metrics are meaningful only after you add representative labelled questions.
- OpenAI generation is optional. Evidence-only mode is clearly labelled and should not be described as LLM-generated output.
- For production: add user accounts and per-user authorization, antivirus/malware scanning, rate limiting, encrypted storage, background processing, backups, and a managed vector database such as Qdrant or pgvector.

## API overview
- `GET /api/health`
- `GET /api/documents`
- `POST /api/upload` (multipart `files`)
- `DELETE /api/documents/{id}`
- `POST /api/ask` (`question`, optional `document_ids`, `top_k`)
- `GET /api/stats`
- `POST /api/evaluate` (optional inline test cases)
