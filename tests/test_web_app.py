"""Authentication, CSRF, ownership, and real PDF scanning integration tests."""
import os
import io
import json
import re
import zipfile
import tempfile
from pathlib import Path

# Set before importing the app so tests never touch local user data.
_test_dir = tempfile.TemporaryDirectory()
os.environ['DATABASE_URL'] = 'sqlite:///' + str(Path(_test_dir.name, 'test.db')).replace('\\', '/')
os.environ['SESSION_SECRET'] = 'test-secret-that-is-long-enough-for-testing-only'
os.environ['OCR_ENGINE'] = 'off'
os.environ.pop('GEMINI_API_KEY', None)

import pymupdf
from fastapi.testclient import TestClient
from app.main import app
from app.database import engine
import atexit
atexit.register(engine.dispose)


def token(response):
    return re.search(r'name="token" value="([^"]+)"', response.text).group(1)


def signup(client, email):
    response = client.get('/signup')
    return client.post('/signup', data={'token': token(response), 'name': 'Test User', 'email': email,
        'password': 'strongpassword123', 'confirm': 'strongpassword123', 'terms': 'on'}, follow_redirects=False)


def pdf_bytes():
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), 'Jane Doe: Python software engineer, experienced in databases.')
    data = doc.tobytes()
    doc.close()
    return data


def test_authentication_csrf_and_scan_ownership():
    alice, bob = TestClient(app), TestClient(app)
    assert alice.get('/dashboard', follow_redirects=False).status_code == 303
    assert alice.post('/signup', data={}).status_code == 403
    assert signup(alice, 'alice@example.com').headers['location'] == '/dashboard'
    assert signup(bob, 'bob@example.com').headers['location'] == '/dashboard'
    response = alice.get('/scan')
    response = alice.post('/scan', data={'token': token(response)}, files={'file': ('cv.pdf', pdf_bytes(), 'application/pdf')}, follow_redirects=False)
    assert response.status_code == 303
    report_url = response.headers['location']
    assert alice.get(report_url).status_code == 200
    assert 'cv.pdf' in alice.get('/history').text
    assert bob.get(report_url).status_code == 404
    assert 'cv.pdf' not in bob.get('/history').text
    cookie = alice.cookies.get('cvtrap_session')
    assert alice.post('/logout', data={'token': token(alice.get('/dashboard'))}, follow_redirects=False).status_code == 303
    alice.cookies.set('cvtrap_session', cookie)
    assert alice.get('/dashboard', follow_redirects=False).status_code == 303


def test_signup_validation_login_and_pdf_validation():
    client = TestClient(app)
    page = client.get('/signup')
    response = client.post('/signup', data={'token': token(page), 'name': 'Test', 'email': 'not-email', 'password': 'short', 'confirm': 'short', 'terms': 'on'})
    assert '12–128' in response.text
    assert signup(client, 'charlie@example.com').status_code == 303
    bad = client.post('/scan', data={'token': token(client.get('/scan'))}, files={'file': ('bad.pdf', b'not a pdf', 'application/pdf')})
    assert 'Missing PDF signature' in bad.text
    client.post('/logout', data={'token': token(client.get('/profile'))})
    page = client.get('/login')
    failed = client.post('/login', data={'token': token(page), 'email': 'charlie@example.com', 'password': 'wrong'})
    assert 'Incorrect email or password' in failed.text
    success = client.post('/login', data={'token': token(failed), 'email': 'charlie@example.com', 'password': 'strongpassword123'}, follow_redirects=False)
    assert success.headers['location'] == '/dashboard'


def test_demo_scans_real_samples_without_adding_to_history(monkeypatch):
    monkeypatch.setenv('GEMINI_API_KEY', '')
    monkeypatch.setenv('MAX_FILES', '5')
    client = TestClient(app)
    assert signup(client, 'demo@example.com').status_code == 303
    demo = client.get('/demo')
    names = re.findall(r'name="samples" value="([^"]+)"', demo.text)
    assert len(names) == 4
    response = client.post('/demo', headers={'X-Demo-View': 'results'},
                           data={'token': token(demo), 'samples': names, 'job': 'Python networking'})
    assert response.status_code == 200
    assert response.text.count('data-risk="HIGH"') == 3
    assert response.text.count('data-risk="LOW"') == 1
    assert 'Compare text' in response.text and 'Job match' in response.text
    assert all(name in response.text for name in names)
    assert names[0] not in client.get('/history').text


def test_demo_restricts_samples_and_handles_partial_uploads(monkeypatch):
    monkeypatch.setenv('GEMINI_API_KEY', '')
    client = TestClient(app)
    csrf = token(client.get('/demo'))
    assert client.post('/demo', data={'samples': '01_clean.pdf'}).status_code == 403
    assert client.post('/demo', data={'token': csrf, 'samples': '../README.md'}).status_code == 400
    response = client.post('/demo', data={'token': csrf}, files=[
        ('files', ('cv.pdf', pdf_bytes(), 'application/pdf')),
        ('files', ('<bad>.pdf', b'not a pdf', 'application/pdf')),
    ])
    assert response.status_code == 200
    assert 'cv.pdf' in response.text and 'Missing PDF signature' in response.text
    assert '&lt;bad&gt;.pdf' in response.text and '<bad>' not in response.text


def test_companion_installation_and_download():
    client = TestClient(app, base_url='https://review.example.org')
    assert client.get('/extension').status_code == 200
    assert client.get('/companion/').status_code == 200
    assert client.get('/companion/sw.js').status_code == 200
    manifest = client.get('/companion/manifest.webmanifest').json()
    assert manifest['share_target']['method'] == 'POST'
    response = client.get('/extension/download')
    with zipfile.ZipFile(io.BytesIO(response.content)) as bundle:
        config = json.loads(bundle.read('manifest.json'))
        assert config['host_permissions'] == ['https://review.example.org/*']
        assert 'downloads' not in config['permissions']
        assert b'https://review.example.org' in bundle.read('server.js')
        assert config['side_panel']['default_path'] in bundle.namelist()
        assert all(n.endswith(('.js', '.json', '.html', '.css', '.png')) for n in bundle.namelist())
    assert TestClient(app, base_url='http://insecure.example').get('/extension/download').status_code == 400


def test_extension_private_scan_save_and_ownership(monkeypatch):
    monkeypatch.setenv('GEMINI_API_KEY', '')
    client = TestClient(app)
    endpoint = '/api/extension/scan'
    assert client.get('/api/extension/session').status_code == 401
    assert signup(client, 'panel@example.com').status_code == 303
    info = client.get('/api/extension/session')
    assert info.headers['cache-control'] == 'no-store'
    assert not info.json()['ai']
    sample = Path('data/sample_cvs/02_white_text_attack.pdf').read_bytes()
    files = {'file': ('evidence.pdf', sample, 'application/pdf')}
    form = {'token':info.json()['csrf'], 'job':'Python'}
    assert client.post(endpoint, files=files).status_code == 403
    assert client.post(endpoint, data={**form,'ai':True}, files=files).status_code == 400
    assert client.post(endpoint, data=form, files={'file':('x.pdf', b'not PDF')}).status_code == 422
    review = client.post(endpoint, data=form, files=files).json()
    assert review['risk']['level'] == 'HIGH' and review['scoring']['engine'] == 'rule-based'
    assert review['sanitization']['removed'] and not review['report'] and not review['previous']
    assert 'evidence.pdf' not in client.get('/history').text
    saved = client.post(endpoint, data={**form,'save':True}, files=files).json()
    assert 'evidence.pdf' in client.get('/history').text
    assert client.post(endpoint, data=form, files=files).json()['previous'] == saved['report']
    other = TestClient(app)
    assert signup(other, 'otherpanel@example.com').status_code == 303
    form['token'] = other.get('/api/extension/session').json()['csrf']
    assert not other.post(endpoint, data=form, files=files).json()['previous']
    assert other.get('/reports/' + str(saved['report'])).status_code == 404


def test_extension_does_not_treat_scans_as_safe(monkeypatch):
    client = TestClient(app)
    assert signup(client, 'scanned@example.com').status_code == 303
    monkeypatch.setenv('OCR_ENGINE', 'tesseract')
    form = {'token':client.get('/api/extension/session').json()['csrf'], 'save':True}
    data = Path('data/sample_cvs/08_scanned_injection.pdf').read_bytes()
    endpoint = '/api/extension/scan'
    rejected = client.post(endpoint, data=form, files={'file':('scan.pdf', data)})
    assert rejected.status_code == 422 and 'incomplete' in rejected.json()['detail']
    with pymupdf.open(stream=data, filetype='pdf') as doc:
        doc.new_page().insert_text((40,40), 'Ordinary text with Python skills')
        partial = client.post(endpoint, data=form, files={'file':('partial.pdf', doc.tobytes())}).json()
    assert partial['incomplete']
    assert 'INCOMPLETE' in client.get('/reports/' + str(partial['report'])).text
    assert 'partial.pdf' in client.get('/history?risk=INCOMPLETE').text

