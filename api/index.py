"""CV TrapCheck serverless API for Vercel. Analysis stays in Python."""
from __future__ import annotations
from typing import List
from fastapi import FastAPI, File, Form, UploadFile, HTTPException
from fastapi.responses import FileResponse
from pathlib import Path
from fastapi.middleware.cors import CORSMiddleware
from modules.pipeline import analyze_document
from modules.ai_analyzer import GeminiAnalyzer, AIError
from modules.pdf_validator import validate_pdf
from utils.configuration import load_settings

app = FastAPI(title="CV TrapCheck API", version="2.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

@app.get("/health")
@app.get("/api/health")
def health():
    return {"ok": True, "service": "CV TrapCheck", "mode": "Gemini" if load_settings().ai_enabled else "rules"}

@app.post("/analyze")
@app.post("/api/analyze")
async def analyze(files: List[UploadFile] = File(...), job: str = Form("")):
    settings = load_settings()
    if len(files) > min(settings.max_files, 5):
        raise HTTPException(400, f"Upload up to {min(settings.max_files, 5)} PDFs per batch.")
    try:
        analyzer = GeminiAnalyzer(settings) if settings.ai_enabled else None
    except AIError:
        analyzer = None
    results, errors, seen = [], [], set()
    for index, upload in enumerate(files, start=1):
        data = await upload.read(4 * 1024 * 1024 + 1)
        check = validate_pdf(upload.filename or "resume.pdf", data, max_file_mb=4, max_pages=settings.max_pages, seen_hashes=seen)
        if not check.ok:
            errors.append({"filename": upload.filename, "error": check.error})
            continue
        try:
            result = analyze_document(check.filename, data, job, settings, candidate_id=f"C{index}", analyzer=analyzer)
            results.append(result.model_dump(mode="json"))
        except Exception:
            errors.append({"filename": upload.filename, "error": "Analysis could not be completed."})
    return {"results": results, "errors": errors, "mode": "Gemini-assisted" if settings.ai_enabled else "Rule-based demo", "count": len(results)}

# Local preview routes. Vercel serves index.html and public assets as static files.
ROOT = Path(__file__).resolve().parent.parent

@app.get("/")
def frontend():
    return FileResponse(ROOT / "index.html")

@app.get("/demo/{filename}")
def demo_file(filename: str):
    safe_name = Path(filename).name
    target = ROOT / "public" / "demo" / safe_name
    if safe_name != filename or not target.is_file():
        raise HTTPException(404, "Demo file not found.")
    return FileResponse(target, media_type="application/pdf")

