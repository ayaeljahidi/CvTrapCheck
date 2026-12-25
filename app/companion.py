"""Authenticated PDF review shared by the browser panel and installed web app."""
import io
import json
import zipfile
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from sqlalchemy import select

from app.database import Session, Scan
from app.session import current, csrf, check_csrf
from modules.ai_analyzer import GeminiAnalyzer
from modules.pdf_validator import validate_pdf
from modules.pipeline import analyze_document
from utils.configuration import load_settings

router = APIRouter()
PANEL = Path(__file__).parent / 'panel'
EXTENSION = Path(__file__).parent / 'extension'
PRIVATE = {'Cache-Control': 'no-store'}


def extension_zip(origin: str) -> bytes:
    """Bind a download to this installation. Never package server credentials."""
    url = urlsplit(origin)
    if not url.hostname or url.username or url.password or url.path or url.query or url.fragment:
        raise ValueError('Expected an origin without a path.')
    if url.scheme != 'https' and not (url.scheme == 'http' and url.hostname in ('127.0.0.1', 'localhost')):
        raise ValueError('Use HTTPS or localhost to install the extension.')
    manifest = json.loads((EXTENSION / 'manifest.json').read_text(encoding='utf8'))
    manifest['host_permissions'] = [f'{url.scheme}://{url.hostname}/*']
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('manifest.json', json.dumps(manifest, indent=2))
        archive.writestr('server.js', 'globalThis.trapServer = ' + json.dumps(origin) + ';')
        for name in ('worker.js', 'detect.js', 'source.js'):
            archive.write(EXTENSION / name, name)
        for name in ('index.html', 'panel.css', 'panel.js', 'mark.png', 'icon.png'):
            archive.write(PANEL / name, name)
    return output.getvalue()


@router.get('/extension/download')
def download(request: Request):
    origin = str(request.base_url).rstrip('/')
    try:
        package = extension_zip(origin)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    return Response(package, media_type='application/zip', headers={
        **PRIVATE, 'Content-Disposition': 'attachment; filename="CV-TrapCheck.zip"',
    })


@router.get('/api/extension/session')
def session_info(request: Request):
    settings = load_settings()
    with Session() as db:
        user = current(request, db)
        if not user:
            raise HTTPException(401, 'Sign in to CV TrapCheck to scan a document.')
        return JSONResponse(dict(name=user.name, csrf=csrf(request), ai=settings.ai_enabled,
                                 maxMB=settings.max_file_mb), headers=PRIVATE)


@router.post('/api/extension/scan')
def scan_pdf(request: Request, file: UploadFile = File(...), token: str = Form(''),
             job: str = Form('', max_length=30000), save: bool = Form(False), ai: bool = Form(False)):
    check_csrf(request, token)
    with Session() as db:
        user = current(request, db)
        if not user:
            raise HTTPException(401, 'Your session expired. Sign in again.')
        uid = user.id
    settings = replace(load_settings(), ocr_engine='off')
    if ai and not settings.ai_enabled:
        raise HTTPException(400, 'Gemini is not configured on this server.')
    data = file.file.read(settings.max_file_mb * 1024 * 1024 + 1)
    check = validate_pdf(file.filename or 'document.pdf', data, max_file_mb=settings.max_file_mb,
                         max_pages=settings.max_pages)
    if not check.ok:
        raise HTTPException(422, check.error)
    try:
        analyzer = GeminiAnalyzer(settings) if ai else None
        result = analyze_document(check.filename, data, job, settings, analyzer=analyzer)
    except Exception:
        raise HTTPException(422, 'Unable to inspect this PDF. Review it manually.') from None
    if not result.content.text.strip() or result.content.is_scanned:
        raise HTTPException(422, 'Inspection incomplete: no reliable text layer. Image-only PDFs require manual review.')
    incomplete = bool(result.content.scanned_pages or result.content.truncated)
    report_id = None
    with Session() as db:
        owner = current(request, db)
        if not owner or owner.id != uid:
            raise HTTPException(401, 'Your session expired. Sign in again.')
        # Match only this account; the fingerprint already exists in saved report JSON.
        previous = db.scalar(select(Scan.id).where(
            Scan.user_id == uid, Scan.result.contains(f'"sha256":"{result.sha256}"')
        ).order_by(Scan.id.desc()).limit(1))
        if save:
            record = Scan(user_id=uid, filename=check.filename,
                          risk='INCOMPLETE' if incomplete else result.risk.level.value,
                          result=result.model_dump_json())
            db.add(record)
            db.commit()
            report_id = record.id

    payload = result.model_dump(mode='json', exclude={'content': True, 'scoring': {
        'original': {'runs'}, 'cleaned': {'runs'}}})
    payload.update(pages=result.content.page_count, incomplete=incomplete,
                   report=report_id, previous=previous)
    return JSONResponse(payload, headers=PRIVATE)
