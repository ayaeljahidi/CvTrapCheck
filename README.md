# CV TrapCheck — Vercel Edition

**A Python-first security scanner for PDF résumés used in AI-assisted recruitment.**
This edition replaces the Streamlit interface with a responsive, animated web experience while
keeping the PDF inspection, injection detection, sanitisation, scoring and risk assessment
pipeline in Python.

## What changed
- Interactive dark security-console interface: animated upload zone, drag-and-drop, demo mode,
  scan feedback, risk filters, expandable evidence panels and responsive layout.
- Python FastAPI serverless API at `api/index.py`; the existing analysis modules remain Python.
- Vercel deployment with static frontend assets and Python functions. No paid UI framework or
  database is required.
- Demo CVs are fictional and served from `public/demo/`.

## Features
- PDF validation and structural inspection.
- Hidden text, metadata, Unicode and prompt-injection signal detection.
- English, French and Arabic rule-based detection.
- Sanitisation with evidence retained for review.
- Optional Google Gemini secondary analysis and evaluation.
- Optional local OCR support in environments that provide Tesseract.
- Risk assessment and original-versus-sanitised score comparison.
- Human-in-the-loop framing: the tool does not reject candidates.

## Run locally
Use Python 3.12+.

```bash
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
uvicorn api.index:app --reload
```

Open `http://127.0.0.1:8000`. For local development, serve `index.html` and `public/`
through a static server or use Vercel CLI (`vercel dev`) so `/api/analyze` routes to FastAPI.

## Deploy free on Vercel
1. Push this folder to a GitHub repository.
2. Import the repository in the Vercel dashboard and select the **Hobby** plan.
3. Framework preset: **Other**. Leave the build command and output directory empty.
4. Deploy. `vercel.json` routes `/api/*` to the Python FastAPI function; `index.html` and
   `public/demo/*` are static assets.
5. Add `GEMINI_API_KEY` in Project → Settings → Environment Variables to enable Gemini analysis. Redeploy after adding it. Create the key in Google AI Studio.

No database or paid service is required for the rule-based demo. Gemini availability, quotas and pricing depend on your Google AI Studio / Cloud account. The rule-based scanner remains available without a key.

### Important Vercel limits
- Vercel Functions accept request bodies up to approximately **4.5 MB**. This project therefore
  limits each PDF to 4 MB and each batch to 5 files; total multipart request size must also stay
  below the platform request-body limit. This is a platform constraint, not an app setting.
- Serverless execution has a time limit and memory limit. Large PDFs, OCR, or slow external model
  calls may exceed the Hobby function duration. The scanner is configured for short demo batches.
- Function storage is ephemeral. Uploaded PDFs are processed in memory and are not persisted by
  this application. Do not treat this as a hardened production document-processing sandbox.
- Tesseract is not bundled in Vercel. OCR is not guaranteed there; scanned/image-only PDFs may
  not have their image text inspected because the serverless deployment does not bundle Tesseract.
- When `GEMINI_API_KEY` is configured, extracted CV text is sent to Google Gemini for scoring and secondary injection review. Obtain consent before processing real CVs and review Google data handling and retention terms.


## Configuration
| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | empty | Gemini API key; empty uses rule-based mode |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model used for evaluation |
| `EVALUATION_REPETITIONS` | `3` | Repeated score evaluations |
| `MAX_PAGES` | `10` | Maximum pages per PDF |
| `MAX_FILES` | `10` | Internal maximum; Vercel UI/API caps batches at 5 |
| `OCR_ENGINE` | `tesseract` | `tesseract` or `off` |

## API
- `GET /api/health` — health and configured mode.
- `POST /api/analyze` — multipart form with one or more `files` PDF fields and optional `job`
  text field. Returns JSON results, findings, warnings and optional scoring.

## Project structure
```text
api/index.py             FastAPI serverless entry point
index.html               Interactive responsive frontend
public/demo/             Fictional demo CV PDFs
modules/                 Python detection, OCR, scoring and reporting pipeline
models/                  Pydantic schemas and enums
utils/                   Configuration and security helpers
tests/                   Python tests
```

## Methodology and responsible use
The original-versus-sanitised score comparison is an indicator, not proof that an AI model was
manipulated. Rule-based scores are keyword demonstrations, not AI judgments. Risk labels are
review signals, not hiring decisions. Human review is required.

PyMuPDF is offered under AGPL-3.0 or a commercial licence; check licensing before distributing a
closed-source product.
