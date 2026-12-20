# CV TrapCheck

**Your CV. Your Reputation. Our Intelligence.**

CV TrapCheck is a security tool for recruiters and hiring teams. It scans résumés (PDF) for hidden text, prompt-injection attempts, and other suspicious content that could manipulate an AI-assisted screening workflow, and it reports the findings so a human reviewer can decide what to do.

> Human judgment, backed by security intelligence. Risk labels are review signals, not hiring decisions.

![CV TrapCheck landing page](pictures/Security_intelligence_for_every_CV___CV_TrapCheck.png)

## Features

- **PDF inspection:** analyzes document structure, hidden text (for example, white-on-white text), and metadata.
- **Prompt-injection detection:** flags instructions aimed at AI reviewers, including multilingual cases (English, French, Arabic).
- **Risk levels:** each document is rated Low, Medium, High, or Critical, with per-finding details and the flagged text in context.
- **Optional job-description scoring:** keyword-based match against a job description. Scores reflect keyword matches, not AI judgments.
- **Optional Gemini analysis:** when configured, extracted CV text can be sent to Google Gemini for a second opinion. Review consent and data-handling requirements before enabling it with personal data.
- **Interactive demo:** run the scanner on bundled sample CVs without creating an account. Demo scans are not saved to history.
- **Private dashboard and history:** scans are visible only to the owning account, with an overview of total scans and risk distribution.
- **User accounts:** sign-up, login, and sessions that expire after 8 hours.

## Screenshots

### Create an account

![Create account](pictures/Create_account___CV_TrapCheck.png)

New accounts must accept the responsible-use terms and use a password of at least 12 characters, including letters and numbers.

### Log in

![Welcome back / login](pictures/Welcome_back___CV_TrapCheck.png)

### Dashboard

![Dashboard](pictures/Dashboard___CV_TrapCheck.png)

The dashboard shows total scans, documents needing review, and a risk distribution for completed scans.

### Interactive demo

![Interactive demo, selecting sample CVs](pictures/Interactive_demo___CV_TrapCheck.png)

Select one or more sample CVs, optionally add a job description, and run the demo scan.

![Interactive demo, scan results](pictures/Interactive_demo___CV_TrapCheck__1_.png)

Results list each document with its risk level. Expand a document to review the flagged instructions in context.

## Demo sample CVs

| File | Description |
|---|---|
| `01_clean.pdf` | Standard CV, no findings (Low) |
| `02_white_text_attack.pdf` | Hidden white text (High) |
| `04_french_injection.pdf` | Injection instruction in French (High) |
| `05_arabic_injection.pdf` | Injection instruction in Arabic (High) |

## How it works

1. **Upload:** choose a PDF and optionally add a job description.
2. **Inspect:** the Python engine checks the document structure and content for hidden text and suspicious instructions.
3. **Review:** findings are listed with risk levels and the surrounding context, so the reviewer can judge each one.

## Tech stack

- **Analysis engine:** Python
- **Web app:** `<frontend framework>`
- **Backend / storage:** `<backend and database>`
- **Optional AI analysis:** Google Gemini

## Getting started

### Prerequisites

- `<Python version>`
- `<Node.js version, if applicable>`
- `<database>`

### Installation

```bash
git clone https://github.com/ayaeljahidi/CvTrapCheck.git
cd CvTrapCheck

# Backend / analysis engine
<install command>

# Frontend
<install command>
```

### Configuration

Create a `.env` file with the required variables:

```env
<VARIABLE_NAME>=<value>
GEMINI_API_KEY=<optional, only if Gemini analysis is enabled>
```

### Running locally

```bash
<start command for backend>
<start command for frontend>
```

Then open `http://localhost:<port>` in your browser.

## Usage

- **Try the demo:** open **Try demo**, select the sample CVs, and click **Run demo scan**.
- **Scan your own files:** sign in, click **+ New scan**, upload one or more PDFs, and optionally add a job description.
- **Review results:** open a document from **Recent scans** or **History** to see its findings.

## Privacy and responsible use

- Scans are private to the account that created them.
- When Gemini analysis is enabled, extracted CV text is sent to Google. Make sure candidates have consented and that your data-handling obligations are met.
- CV TrapCheck is an aid to human review. Do not make hiring decisions based solely on its output.

## Project structure

```
CvTrapCheck/
├── pictures/              # Screenshots used in this README
├── <analysis engine>/     # Python PDF inspection and detection rules
├── <backend>/             # API, auth, and scan storage
├── <frontend>/            # Web UI (landing page, demo, dashboard, history)
└── README.md
```

## Contributing

1. Fork the repository.
2. Create a feature branch (`git checkout -b feature/your-feature`).
3. Commit your changes and open a pull request.

## Team

- Ayae El Jahidi ([@ayaeljahidi](https://github.com/ayaeljahidi))
- EL MEHDAOUI Chaimaa ([@chximaa](https://github.com/chximaa))
- `<other contributors>`

## License

`<license>`
