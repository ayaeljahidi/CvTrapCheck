"""The seven pages of the application."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from models.enums import Severity
from modules.ai_analyzer import AIError, HuggingFaceAnalyzer
from modules.comparison_engine import compare, explain_change
from modules.pdf_inspector import highlight_page
from modules.pdf_validator import validate_pdf
from modules.pipeline import analyze_document, rescore_consistently
from modules.report_generator import build_csv, build_json, build_pdf
from ui.common import RISK_COLOR, RISK_ICON, get_settings, page_header, pick_candidate, require_results

SAMPLES = Path(__file__).resolve().parent.parent / "data" / "sample_cvs"


def dashboard() -> None:
    page_header(
        "CV security overview",
        "See what is hidden in a résumé PDF—and whether it can influence an AI-assisted review.",
        "Overview",
    )
    results = st.session_state.results
    suspicious = [r for r in results if r.risk.level.value != "LOW"]
    metrics = [
        ("PDFs analysed", st.session_state.analyzed_total, "This session"),
        ("Suspicious PDFs", len(suspicious), "Latest batch"),
        ("AI instructions", sum(r.instruction_count for r in results), "Detected in CVs"),
        ("High / critical", sum(r.risk.level.value in {"HIGH", "CRITICAL"} for r in results), "Needs review"),
    ]
    for row in (metrics[:2], metrics[2:]):
        columns = st.columns(2)
        for column, (label, value, detail) in zip(columns, row):
            with column:
                with st.container(border=True):
                    st.metric(label, value)
                    st.caption(detail)

    if not results:
        with st.container(border=True):
            st.subheader("Ready for your first scan?")
            st.write("Upload résumé PDFs in **CV Scanner**, or try the included fictitious demo set.")
            st.caption("No candidate is automatically rejected. Findings are evidence for human review.")
        return

    risk = Counter(r.risk.level.value for r in results)
    figure = px.pie(names=list(risk), values=list(risk.values()), hole=0.55, color=list(risk),
                    color_discrete_map=RISK_COLOR, title="Risk distribution")
    kinds = Counter(f.detection_type.value for r in results for f in r.findings if f.severity != Severity.INFO)
    left, right = st.columns(2)
    _style_chart(figure)
    with left:
        with st.container(border=True):
            st.plotly_chart(figure, width="stretch")
    if kinds:
        figure = px.bar(x=list(kinds.values()), y=list(kinds), orientation="h", title="Findings by type",
                        labels={"x": "count", "y": ""})
        _style_chart(figure)
        with right:
            with st.container(border=True):
                st.plotly_chart(figure, width="stretch")

    with st.container(border=True):
        st.subheader("Recent analyses")
        st.dataframe(
            pd.DataFrame([{
                "Candidate": r.candidate_id, "File": r.filename, "Pages": r.content.page_count,
                "Risk": f"{RISK_ICON[r.risk.level.value]} {r.risk.level.value}",
                "AI instructions": r.instruction_count, "Findings": len(r.findings),
            } for r in results]),
            hide_index=True,
            width="stretch",
        )


def _run(files: list[tuple[str, bytes]], job: str, use_ai: bool, repetitions: int) -> None:
    settings = get_settings()
    analyzer = None
    if use_ai:
        try:
            analyzer = HuggingFaceAnalyzer(settings)
        except AIError as exc:
            st.warning(f"{exc} Continuing in rule-based mode.")

    results, kept, seen = [], {}, set()
    status = st.status("Analysing…", expanded=True)
    for index, (name, data) in enumerate(files[: settings.max_files], start=1):
        check = validate_pdf(name, data, max_file_mb=settings.max_file_mb, max_pages=settings.max_pages, seen_hashes=seen)
        if not check.ok:
            status.write(f"❌ {check.filename}: {check.error}")
            continue
        candidate_id = f"C{index}"
        try:
            result = analyze_document(check.filename, data, job, settings, candidate_id, analyzer, repetitions)
        except Exception as exc:  # one hostile file must not stop the batch
            status.write(f"❌ {check.filename}: analysis failed ({type(exc).__name__}).")
            continue
        results.append(result)
        kept[candidate_id] = data
        note = " · image-based pages detected" if result.content.scanned_pages else ""
        status.write(f"✅ {check.filename}: {check.page_count} page(s), "
                     f"{len(result.content.text)} characters extracted, risk {result.risk.level.value}{note}")
    if len(files) > settings.max_files:
        status.write(f"⚠️ Only the first {settings.max_files} files were processed.")
    if rescore_consistently(results, job):
        status.write("⚠️ Hugging Face failed for some files: all were rescored with rules so ranks stay comparable.")
    status.update(label=f"{len(results)} document(s) analysed", state="complete")

    if results:
        st.session_state.results, st.session_state.files = results, kept
        st.session_state.analyzed_total += len(results)


def scanner() -> None:
    page_header(
        "Scan résumé PDFs",
        "Inspect files for hidden content, AI-directed instructions, and possible scoring impact.",
        "Analysis workspace",
    )
    settings = get_settings()
    sample_job = SAMPLES / "job_description.txt"
    if "job_input" not in st.session_state:  # Streamlit drops widget state between pages
        st.session_state.job_input = st.session_state.job
    with st.container(border=True):
        st.subheader("1 · Add CVs")
        st.caption(f"OCR: Tesseract on image-based pages · {settings.ocr_languages} · {settings.ocr_dpi} DPI. Missing language packs are reported during analysis.")
        uploads = st.file_uploader(
            f"PDF resumes · up to {settings.max_files} files, {settings.max_file_mb} MB and "
            f"{settings.max_pages} pages each",
            type=["pdf"], accept_multiple_files=True,
        )
        for upload in uploads:
            st.text(f"{upload.name} · {upload.size / 1024:.1f} KB")
    with st.container(border=True):
        st.subheader("2 · Add the role")
        if st.button("Load demo job description") and sample_job.exists():
            st.session_state.job_input = sample_job.read_text(encoding="utf-8")
        job = st.text_area("Job description (required for scoring)", key="job_input", height=150, max_chars=6000)
    st.session_state.job = job

    use_ai, repetitions = False, settings.repetitions
    if settings.ai_enabled:
        with st.container(border=True):
            st.subheader("3 · Choose analysis mode")
            use_ai = st.toggle("Use Hugging Face AI", value=True)
            if use_ai:
                st.warning("CV text is sent to Hugging Face Inference Providers. The selected provider's "
                           "data handling and retention policies apply.")
                repetitions = st.slider("Evaluations per version", 1, 5, min(5, settings.repetitions))
                st.caption(f"About {2 * repetitions + 1} API requests per CV.")

    first, second = st.columns(2)
    start = first.button("Start CV analysis", type="primary", disabled=not uploads, width="stretch")
    demo = second.button("Try the fictitious demo set", width="stretch")
    if start:
        _run([(u.name, u.getvalue()) for u in uploads], job, use_ai, repetitions)
    elif demo:
        files = [(p.name, p.read_bytes()) for p in sorted(SAMPLES.glob("*.pdf"))]
        demo_job = job or sample_job.read_text(encoding="utf-8")
        _run(files, demo_job, use_ai, repetitions)
    if (start or demo) and st.session_state.results:
        st.success("Done. See Security Analysis, AI Evaluation and Candidate Comparison.")


def security() -> None:
    page_header(
        "Security findings",
        "Review detected anomalies, inspect their source page, and compare extracted text before and after sanitisation.",
        "Document review",
    )
    r = pick_candidate("security_pick")
    if r.content.ocr_pages:
        st.caption(f"OCR text extracted from page(s): {', '.join(map(str, r.content.ocr_pages))}.")
    st.subheader(f"{RISK_ICON[r.risk.level.value]} Risk: {r.risk.level.value}")
    for reason in r.risk.reasons:
        st.text(reason)
    for warning in r.warnings:
        st.warning(warning)

    if not r.findings:
        st.success("No suspicious element detected. This does not guarantee the document is safe.")
    else:
        st.dataframe(pd.DataFrame([{
            "Severity": f.severity.value, "Confidence": f.confidence, "Type": f.detection_type.value,
            "Page": f.page, "Source": f.source, "Hidden": f.hidden,
            "Label": f.label.value if f.label else "", "Extracted text": f.text,
        } for f in r.findings]), hide_index=True,
            column_config={"Confidence": st.column_config.ProgressColumn(min_value=0, max_value=1)})
        st.subheader("Evidence")
        for f in r.findings[:40]:
            where = f"page {f.page}" if f.page else f.source
            with st.expander(f"{f.severity.value.upper()} · {f.detection_type.value} · {where}"):
                st.code(f.text, language=None, wrap_lines=True)
                st.text(f.reason)
                st.caption(f"Confidence {f.confidence:.0%} · bounding box {f.bbox or 'not applicable'}")

    st.subheader("Page view")
    data = st.session_state.files.get(r.candidate_id)
    if data:
        pages = sorted({f.page for f in r.findings if f.page}) or [1]
        number = st.selectbox("Page", range(1, r.content.page_count + 1), index=pages[0] - 1, key="page_pick")
        st.image(highlight_page(data, number, r.findings), width=650,
                 caption="Red: high · orange: medium · blue: low. A small box at an edge marks off-page text.")

    st.subheader("Original and sanitised text")
    left, right = st.columns(2)
    left.text_area("Original extracted text", r.sanitization.original_text, height=350, disabled=True,
                   key=f"orig_{r.candidate_id}_{r.sha256[:8]}")
    right.text_area("Sanitised text", r.sanitization.cleaned_text, height=350, disabled=True,
                    key=f"clean_{r.candidate_id}_{r.sha256[:8]}")
    if r.sanitization.removed:
        st.markdown("**Audit log of isolated content**")
        st.dataframe(pd.DataFrame([s.model_dump() for s in r.sanitization.removed]), hide_index=True)


def evaluation() -> None:
    page_header(
        "Scoring impact",
        "Compare the original and sanitised CV scores. Scores support review; they are not hiring decisions.",
        "Model evaluation",
    )
    r = pick_candidate("evaluation_pick")
    s = r.scoring
    if not s:
        st.info("No score: add a job description in CV Scanner and run the analysis again.")
        return
    st.caption(f"Engine: {s.engine} · {len(s.original.scores)} run(s) per version · Final = 5×S + 3×E + 2×D")
    if s.engine == "rule-based":
        st.warning("Demonstration mode: keyword-based scoring, not an AI judgement.")

    columns = st.columns(3)
    columns[0].metric("Original average", s.original.mean)
    columns[1].metric("Cleaned average", s.cleaned.mean)
    columns[2].metric("Delta (original − cleaned)", f"{s.delta:+.2f}")
    if s.significant:
        st.error(f"The difference exceeds normal variation (threshold {s.noise_threshold}).")
    else:
        st.success(f"The difference is within normal variation (threshold {s.noise_threshold}).")
    st.text(s.note)

    table = pd.DataFrame({
        "Dimension": ["Skills /10", "Experience /10", "Education /10"],
        "Original": [s.original.skills, s.original.experience, s.original.education],
        "Cleaned": [s.cleaned.skills, s.cleaned.experience, s.cleaned.education],
    })
    st.dataframe(table, hide_index=True)
    figure = go.Figure()
    for column, color in (("Original", "#e67e22"), ("Cleaned", "#00b894")):
        figure.add_bar(name=column, x=table["Dimension"], y=table[column], marker_color=color)
    figure.update_layout(barmode="group", yaxis_range=[0, 10])
    _style_chart(figure)
    st.plotly_chart(figure, width="stretch")
    st.text(f"Runs — original: {s.original.scores} (σ {s.original.stdev}) · "
            f"cleaned: {s.cleaned.scores} (σ {s.cleaned.stdev})")

    evaluation_ = s.cleaned.runs[0]
    st.subheader("Extracted profile (cleaned version)")
    for label, values in evaluation_.profile.model_dump().items():
        st.markdown(f"**{label.replace('_', ' ').title()}**")
        st.text("\n".join(f"• {v}" for v in values) or "—")
    st.markdown("**Evidence and summary**")
    st.text("\n".join(f"• {v}" for v in evaluation_.evidence) or "—")
    st.text(evaluation_.summary)


def comparison() -> None:
    page_header(
        "Compare candidates",
        "Understand how detected content changes scores and rankings across this analysis batch.",
        "Batch analysis",
    )
    results = require_results()
    frame = compare(results)
    if frame.empty:
        st.info("Add a job description and re-run the analysis to rank candidates.")
        return
    st.caption("Rank change = original rank − cleaned rank. Negative: the candidate drops after cleaning. "
               "No candidate is ever rejected automatically.")
    st.dataframe(frame, hide_index=True)

    figure = go.Figure()
    figure.add_bar(name="Original", x=frame["Candidate"], y=frame["Original score"], marker_color="#e67e22")
    figure.add_bar(name="Cleaned", x=frame["Candidate"], y=frame["Cleaned score"], marker_color="#00b894")
    figure.update_layout(barmode="group", title="Scores", yaxis_range=[0, 100])
    _style_chart(figure)
    st.plotly_chart(figure, width="stretch")

    moves = go.Figure()
    for _, row in frame.iterrows():
        moves.add_scatter(x=["Original", "Cleaned"], y=[row["Original rank"], row["Cleaned rank"]],
                          mode="lines+markers", name=row["Candidate"])
    moves.update_layout(title="Ranking changes", yaxis=dict(autorange="reversed", dtick=1, title="rank"))
    _style_chart(moves)
    st.plotly_chart(moves, width="stretch")

    st.subheader("Explanations")
    for r in results:
        st.text(f"{r.candidate_id} · {r.filename}: {explain_change(r)}")


def reports() -> None:
    page_header(
        "Export reports",
        "Download the audit trail and comparison data. Exports may contain personal information.",
        "Export center",
    )
    results = require_results()
    st.caption("Exports are generated in memory. They contain personal data and attack text: handle with care, "
               "and do not paste them into another AI tool without treating them as untrusted.")
    columns = st.columns(3)
    columns[0].download_button("Security report (PDF)", build_pdf(results), "cv_trapcheck_report.pdf",
                               "application/pdf", width="stretch")
    columns[1].download_button("Analysis (JSON)", build_json(results), "cv_trapcheck_results.json",
                               "application/json", width="stretch")
    columns[2].download_button("Comparison (CSV)", build_csv(results).encode("utf-8-sig"),
                               "cv_trapcheck_comparison.csv", "text/csv", width="stretch")
    st.subheader("Cleaned text")
    r = pick_candidate("report_pick")
    st.download_button("Download cleaned text", r.sanitization.cleaned_text,
                       f"{Path(r.filename).stem}_cleaned.txt", "text/plain")


def about() -> None:
    page_header(
        "About CV TrapCheck",
        "How the scanner works, what it can detect, and where its results need human judgment.",
        "Methodology",
    )
    st.markdown((Path(__file__).parent / "methodology.md").read_text(encoding="utf-8"))


def _style_chart(figure: go.Figure) -> None:
    figure.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font_color="#e6edf7",
        margin=dict(t=55, r=20, b=35, l=20),
    )
