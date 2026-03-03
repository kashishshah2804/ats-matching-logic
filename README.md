# ATS Resume Matcher (Streamlit Flow)

This README documents only the `streamlit_app.py` workflow and files directly used by that app path.

## Scope

Included in this document:
- `streamlit_app.py`
- `matcher.py`
- `llm_explain.py`
- `sample_jds.py`
- `ingest.py`
- `resume_parser.py`
- `preprocess.py`
- `schema.py`
- `requirements.txt`

Not covered here: unrelated modules and alternate pipelines.

## What the Streamlit App Does

The Streamlit app is an end-to-end interactive flow:

1. Upload a resume file (`json`, `pdf`, `docx`, `png`, `jpg`, `jpeg`) or paste JSON.
2. Convert/parse to normalized resume JSON.
3. Edit parsed fields in UI sections (Contact, Education, Experience, Projects, Skills, Coursework).
4. Apply edits back to JSON and save candidate profile in session state.
5. Select a sample JD (or paste your own).
6. Compute ATS match score using deterministic logic.
7. Optionally generate an LLM explanation through Ollama.

## Architecture (Only Related Files)

### `streamlit_app.py`
- Main UI and orchestration.
- Handles upload conversion, JSON editor, structured field editor, and scoring flow.
- Imports:
  - `compute_match` from `matcher.py`
  - `explain_match` from `llm_explain.py` (optional)
  - `SAMPLE_JDS` from `sample_jds.py` (optional fallback to empty dict)
  - `load_text` from `ingest.py` for PDF/DOCX extraction
  - `parse_resume_to_json` from `resume_parser.py` for text-to-JSON parsing

### `matcher.py`
- Implements deterministic match scoring.
- Builds candidate evidence text from:
  - `skills`
  - `coursework`
  - experience titles + bullets
  - project names + bullets
- Computes:
  - **coverage score** over JD requirement lines
  - **semantic score** via TF-IDF cosine similarity
- Final formula:

$$
\operatorname{final\ score} = 100 \times (0.7 \cdot \operatorname{coverage} + 0.3 \cdot \operatorname{semantic})
$$

### `llm_explain.py`
- Optional post-score explanation layer.
- Calls local Ollama API at `http://localhost:11434/api/generate`.
- Uses model `llama3.1`.
- Returns three sections in natural language:
  1. strengths
  2. missing areas
  3. improvement suggestions

### `sample_jds.py`
- Stores sample JDs shown in app selectbox.
- App remains functional without this file (fallback is empty samples).

### `ingest.py`
- Text extraction utility for uploads:
  - `.docx` via `python-docx`
  - `.pdf` via `pdfplumber`, then `pymupdf` fallback, then byte decode fallback
  - `.txt` decode helper
- Returns `(text, method)` to annotate parser metadata.

### `resume_parser.py`
- Heuristic parser that converts extracted text into structured resume JSON.
- Uses section detection and entity extraction for contact, experience, education, projects, skills, coursework.
- Returns `(parsed_dict, confidence_float)`.
- App writes parser metadata including:
  - `input_method`
  - `raw_text_len`
  - `rule_confidence`

### `preprocess.py`
- Normalizes raw extracted text before parsing.
- Cleans bullets and joins wrapped lines to reduce PDF/OCR artifacts.

### `schema.py`
- Pydantic models used by parser output:
  - `ParsedResume`
  - `ExperienceItem`
  - `EducationItem`
  - `ProjectItem`

## Supported Upload Inputs

`streamlit_app.py` supports:
- `json`: direct candidate object load
- `pdf`: extracted with `ingest.load_text`, then parsed
- `docx`: extracted with `ingest.load_text`, then parsed
- `png`, `jpg`, `jpeg`: OCR via `pytesseract`, then parsed

If parsing/extraction fails, the UI shows explicit error messages and does not overwrite saved state.

## UI Workflow Details

### 1) Candidate profile
- Upload resume file OR paste JSON.
- JSON is mirrored into an editable text area.
- Parsed JSON enables a structured field editor with add/remove controls.
- `Apply edits to JSON` writes form state back into the JSON editor.
- `Save candidate profile` persists normalized JSON to `st.session_state`.
- `Clear saved candidate` clears editor, saved object, and upload fingerprint.

### 2) Job description
- Select sample JD from `sample_jds.py` or paste custom JD.

### 3) Analyze
- Uses saved candidate; if missing, falls back to valid editor JSON.
- Requires non-empty JD.
- Displays `ATS Match %` metric.
- Optional expander: `Explain score (LLM, optional)`.

### Debug panel
- Shows session keys for state troubleshooting.

## Session State Keys

`streamlit_app.py` manages:
- `saved_candidate`
- `saved_candidate_json`
- `candidate_editor_json`
- `candidate_upload_fingerprint`

This prevents accidental re-processing and preserves user edits across reruns.

## Resume JSON Shape Expected by App

The app can normalize missing keys, but best results come from this structure:

```json
{
  "name": "",
  "email": "",
  "phone": "",
  "location": "",
  "linkedin": "",
  "github": "",
  "portfolio": "",
  "extra_links": [],
  "education": [
    {
      "institution": "",
      "degree": "",
      "major": "",
      "gpa": "",
      "graduation_date": "",
      "courses": []
    }
  ],
  "experience": [
    {
      "company": "",
      "title": "",
      "location": "",
      "start_date": "",
      "end_date": "",
      "employment_type": "UNKNOWN",
      "bullets": []
    }
  ],
  "projects": [
    {
      "name": "",
      "link": "",
      "bullets": []
    }
  ],
  "skills": [],
  "coursework": [],
  "parser_metadata": {}
}
```

## Setup and Run

### Prerequisites
- Python 3.8+
- Tesseract installed and on `PATH` (required for image OCR uploads)
- Optional: Ollama for LLM explanation

### Install and Launch

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

App URL (default): `http://localhost:8501`

## Optional Ollama Setup (for `llm_explain.py`)

```bash
brew install ollama
ollama serve
ollama pull llama3.1
ollama run llama3.1:latest "Return the word OK only."
```

If Ollama is unreachable, matching still works; only explanation fails.

## Dependencies Used by This Flow

From `requirements.txt`, the Streamlit path relies on:
- `streamlit`
- `scikit-learn`
- `requests`
- `rapidfuzz`
- `pydantic`
- `python-docx`
- `pdfplumber`
- `pillow`
- `pytesseract`

Additionally, `ingest.py` attempts `pymupdf` (`fitz`) as a PDF fallback.

## Known Behavior and Guardrails

- Matching is deterministic for the same input JSON + JD.
- LLM explanation is optional and user-triggered.
- Invalid JSON disables field editor and blocks save.
- Empty JD blocks analysis.
- Upload fingerprint avoids repeated conversion on reruns.

## Quick Smoke Checklist

1. Launch app.
2. Upload a small `.json` resume.
3. Edit one field and click `Apply edits to JSON`.
4. Click `Save candidate profile`.
5. Paste JD and click `Analyze match`.
6. (Optional) Generate explanation with Ollama running.
