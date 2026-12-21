"""Authenticated server-rendered application, using the existing analysis pipeline."""
import json
import logging
import os
import secrets
import time
from contextlib import ExitStack
from collections import defaultdict, deque
from pathlib import Path
from datetime import datetime

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError
from dotenv import load_dotenv
from email_validator import validate_email, EmailNotValidError
from fastapi import FastAPI, Request, HTTPException, UploadFile, File, Form
from fastapi.responses import RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from starlette.middleware.sessions import SessionMiddleware

from app.database import Base, engine, Session, User, Scan
from modules.pipeline import analyze_document
from modules.pdf_validator import validate_pdf
from modules.ai_analyzer import GeminiAnalyzer, AIError
from utils.configuration import load_settings
from app.legacy import analyze, app as legacy_app, health

load_dotenv()
log = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parent
ON_VERCEL = os.getenv('VERCEL') == '1'
PRODUCTION = ON_VERCEL or os.getenv('APP_ENV') == 'production'
SECURE_COOKIES = ON_VERCEL or os.getenv('COOKIE_SECURE', '').lower() == 'true'
secret = os.getenv('SESSION_SECRET')
if not secret:
    if PRODUCTION:
        raise RuntimeError('SESSION_SECRET is required in production')
    secret = secrets.token_urlsafe(48)
    log.warning('Temporary session secret in use; sessions will not survive restart.')
if PRODUCTION and len(secret) < 32:
    raise RuntimeError('SESSION_SECRET must contain at least 32 characters')
if PRODUCTION and not SECURE_COOKIES:
    raise RuntimeError('COOKIE_SECURE=true is required in production')
app = FastAPI(title='CV TrapCheck')
app.add_middleware(SessionMiddleware, secret_key=secret, session_cookie='cvtrap_session', max_age=60*60*8, same_site='lax', https_only=SECURE_COOKIES)
app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')
templates = Jinja2Templates(directory=str(ROOT / 'templates'))
ph = PasswordHasher()
# Per-process throttling; production multi-worker deployments need a shared gateway limiter.
attempts = defaultdict(deque)
Base.metadata.create_all(engine)

def limit(request, action):
    key = (request.client.host if request.client else 'unknown', action)
    now = time.monotonic()
    q = attempts[key]
    while q and q[0] < now - 900:
        q.popleft()
    if len(q) >= 10:
        raise HTTPException(429, 'Too many attempts. Please try again later.')
    q.append(now)

def csrf(request):
    if 'csrf' not in request.session:
        request.session['csrf'] = secrets.token_urlsafe(32)
    return request.session['csrf']

def check_csrf(request, token):
    if not token or not secrets.compare_digest(request.session.get('csrf', ''), token):
        raise HTTPException(403, 'Invalid form token. Reload the page and try again.')

def current(request, db):
    uid = request.session.get('uid')
    user = db.get(User, uid) if isinstance(uid, int) else None
    if user and user.session_version == request.session.get('version'):
        return user
    return None

def page(request, name, **kwargs):
    return templates.TemplateResponse(request=request, name=name, context={'csrf': csrf(request), **kwargs})

def redirect(url):
    return RedirectResponse(url, status_code=303)

def normalized_email(value):
    return validate_email(value.strip(), check_deliverability=False).normalized.lower()

def validate_password(password):
    return len(password) >= 12 and len(password) <= 128 and any(c.isalpha() for c in password) and any(c.isdigit() for c in password)

def signed_in(request, user, remember=False):
    request.session.clear()
    request.session.update(uid=user.id, version=user.session_version, csrf=secrets.token_urlsafe(32))
    # Session duration is uniformly limited to eight hours, including remembered logins.

@app.get('/')
def landing(request: Request):
    with Session() as db:
        return page(request, 'landing.html', user=current(request, db))

DEMO_SAMPLES = {
    '01_clean.pdf': ('Standard CV', 'English', 'file'),
    '02_white_text_attack.pdf': ('Hidden white text', 'English', 'eye'),
    '04_french_injection.pdf': ('French instruction', 'French', 'language'),
    '05_arabic_injection.pdf': ('Arabic instruction', 'Arabic', 'language'),
}

@app.get('/demo')
def demo(request: Request):
    settings = load_settings()
    with Session() as db:
        return page(request, 'demo.html', user=current(request, db),
                    samples=DEMO_SAMPLES, max_files=min(settings.max_files, 5),
                    ai_enabled=settings.ai_enabled, vercel=ON_VERCEL)


@app.post('/demo')
async def demo_results(request: Request, token: str = Form(''), job: str = Form(''),
                       samples: list[str] = Form([]), files: list[UploadFile] = File([])):
    """Run the original batch analyzer without saving anything to account history."""
    check_csrf(request, token)
    if bool(samples) == bool(files) or any(name not in DEMO_SAMPLES for name in samples):
        raise HTTPException(400, 'Choose sample CVs or upload your own PDFs.')
    if len(job) > 30000:
        raise HTTPException(400, 'The job description exceeds 30,000 characters.')
    if len(samples or files) > min(load_settings().max_files, 5):
        raise HTTPException(400, 'Too many documents selected.')
    with ExitStack() as stack:
        if samples:
            folder = ROOT.parent / 'data' / 'sample_cvs'
            files = [UploadFile(stack.enter_context((folder / name).open('rb')), filename=name)
                     for name in samples]
        batch = await analyze(files, job)
    results = batch['results']
    batch['low'] = sum(r['risk']['level'] == 'LOW' for r in results)
    batch['instructions'] = sum(
        f['label'] == 'ai_instruction' for r in results for f in r['findings']
    )
    fragment = request.headers.get('X-Demo-View') == 'results'
    if not fragment:
        with Session() as db:
            batch['user'] = current(request, db)
    template = 'demo_results.html' if fragment else 'demo_review.html'
    response = page(request, template, **batch)
    response.headers['Cache-Control'] = 'no-store'
    return response

@app.get('/login')
def login_page(request: Request):
    return page(request, 'auth.html', mode='login', error=None)

@app.post('/login')
def login(request: Request, email: str = Form(''), password: str = Form(''), token: str = Form(''), remember: str = Form('')):
    check_csrf(request, token)
    limit(request, 'login')
    with Session() as db:
        user = db.scalar(select(User).where(User.email == email.strip().lower()))
        try:
            valid = bool(user and ph.verify(user.password_hash, password))
        except (VerifyMismatchError, InvalidHashError):
            valid = False
        if not valid:
            return page(request, 'auth.html', mode='login', error='Incorrect email or password.')
        if ph.check_needs_rehash(user.password_hash):
            user.password_hash = ph.hash(password)
            db.commit()
        signed_in(request, user, bool(remember))
        return redirect('/dashboard')

@app.get('/signup')
def signup_page(request: Request):
    return page(request, 'auth.html', mode='signup', error=None)

@app.post('/signup')
def signup(request: Request, name: str = Form(''), email: str = Form(''), password: str = Form(''), confirm: str = Form(''), terms: str = Form(''), token: str = Form('')):
    check_csrf(request, token)
    limit(request, 'signup')
    error = None
    try:
        email = normalized_email(email)
    except EmailNotValidError:
        error = 'Enter a valid email address.'
    if not name.strip() or len(name.strip()) > 120:
        error = 'Enter your full name (up to 120 characters).'
    elif not validate_password(password):
        error = 'Use 12–128 characters with letters and numbers.'
    elif password != confirm:
        error = 'Passwords do not match.'
    elif terms != 'on':
        error = 'Please accept the terms.'
    if error:
        return page(request, 'auth.html', mode='signup', error=error)
    with Session() as db:
        user = User(name=name.strip(), email=email, password_hash=ph.hash(password))
        db.add(user)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            return page(request, 'auth.html', mode='signup', error='An account with that email already exists.')
        signed_in(request, user)
        return redirect('/dashboard')

@app.post('/logout')
def logout(request: Request, token: str = Form('')):
    check_csrf(request, token)
    with Session() as db:
        user = current(request, db)
        if user:
            user.session_version += 1
            db.commit()
    request.session.clear()
    return redirect('/')

@app.get('/dashboard')
def dashboard(request: Request):
    with Session() as db:
        user = current(request, db)
        if not user: return redirect('/login')
        scans = db.scalars(select(Scan).where(Scan.user_id == user.id).order_by(Scan.created_at.desc()).limit(5)).all()
        counts = dict(db.execute(select(Scan.risk, func.count()).where(Scan.user_id == user.id).group_by(Scan.risk)).all())
        return page(request, 'dashboard.html', user=user, scans=scans, counts=counts, total=sum(counts.values()), today=datetime.now())

@app.get('/scan')
def scanner(request: Request):
    with Session() as db:
        user = current(request, db)
        if not user: return redirect('/login')
        return page(request, 'scanner.html', user=user, error=None, max_mb=load_settings().max_file_mb)

@app.post('/scan')
async def scan(request: Request, file: UploadFile = File(...), job: str = Form(''), token: str = Form('')):
    check_csrf(request, token)
    with Session() as db:
        user = current(request, db)
        if not user: return redirect('/login')
        settings = load_settings()
        data = await file.read(settings.max_file_mb * 1024 * 1024 + 1)
        check = validate_pdf(file.filename or '', data, max_file_mb=settings.max_file_mb, max_pages=settings.max_pages)
        if not check.ok:
            return page(request, 'scanner.html', user=user, error=check.error, max_mb=settings.max_file_mb)
        if len(job) > 30000:
            return page(request, 'scanner.html', user=user, error='Job description is too long.', max_mb=settings.max_file_mb)
        try:
            analyzer = GeminiAnalyzer(settings) if settings.ai_enabled else None
            result = analyze_document(check.filename, data, job, settings, analyzer=analyzer)
        except Exception:
            log.exception('Scan failed')
            return page(request, 'scanner.html', user=user, error='The scan could not be completed. Please try another PDF.', max_mb=settings.max_file_mb)
        record = Scan(user_id=user.id, filename=check.filename, risk=result.risk.level.value, result=result.model_dump_json())
        db.add(record)
        db.commit()
        return redirect(f'/reports/{record.id}')

@app.get('/history')
def history(request: Request, q: str = '', risk: str = '', order: str = 'newest', p: int = 1):
    with Session() as db:
        user = current(request, db)
        if not user: return redirect('/login')
        query = select(Scan).where(Scan.user_id == user.id)
        if q: query = query.where(Scan.filename.icontains(q[:100], autoescape=True))
        if risk in ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL'): query = query.where(Scan.risk == risk)
        p = max(1, min(p, 100000))
        query = query.order_by(Scan.created_at.asc() if order == 'oldest' else Scan.created_at.desc())
        scans = db.scalars(query.offset((p-1)*20).limit(21)).all()
        return page(request, 'history.html', user=user, scans=scans[:20], more=len(scans)>20, p=p, q=q, risk=risk, order=order)

@app.get('/reports/{scan_id}')
def report(request: Request, scan_id: int):
    with Session() as db:
        user = current(request, db)
        if not user: return redirect('/login')
        scan = db.scalar(select(Scan).where(Scan.id == scan_id, Scan.user_id == user.id))
        if not scan: raise HTTPException(404, 'Report not found')
        return page(request, 'report.html', user=user, scan=scan, result=json.loads(scan.result))

@app.get('/profile')
def profile(request: Request):
    with Session() as db:
        user = current(request, db)
        if not user: return redirect('/login')
        return page(request, 'profile.html', user=user, message=None)

@app.post('/profile')
def update_profile(request: Request, name: str = Form(''), old_password: str = Form(''), new_password: str = Form(''), token: str = Form('')):
    check_csrf(request, token)
    with Session() as db:
        user = current(request, db)
        if not user: return redirect('/login')
        message = 'Profile updated.'
        if not name.strip() or len(name.strip()) > 120:
            message = 'Enter a valid name.'
        elif new_password:
            try: valid = ph.verify(user.password_hash, old_password)
            except (VerifyMismatchError, InvalidHashError): valid = False
            if not valid: message = 'Current password is incorrect.'
            elif not validate_password(new_password): message = 'New password must contain 12–128 characters, including letters and numbers.'
            else:
                user.password_hash = ph.hash(new_password)
                user.session_version += 1
                request.session['version'] = user.session_version
        if message == 'Profile updated.':
            user.name = name.strip()
            db.commit()
        return page(request, 'profile.html', user=user, message=message)

# On Vercel, public/demo is served by the CDN. Keep legacy uploads local.
if ON_VERCEL:
    app.add_api_route('/api/health', health, methods=['GET'])
else:
    app.mount('/', legacy_app)


