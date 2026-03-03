# streamlit_app.py
# Stable Streamlit flow:
# 1) Upload resume (pdf/docx/json/png/jpg/jpeg) OR paste JSON
# 2) View and edit parsed fields (Contact, Education, Experience, Projects, Skills, Coursework)
# 3) Click "Apply edits to JSON" then "Save candidate profile"
# 4) Select/paste JD
# 5) Click Analyze to get ATS Match %

from __future__ import annotations

import io
import json
import streamlit as st

# Sample JDs
try:
    from sample_jds import SAMPLE_JDS
except Exception:
    SAMPLE_JDS = {}

# Matching
from matcher import compute_match  # returns % score

# Optional explanation via Ollama (only when user clicks)
try:
    from llm_explain import explain_match
    LLM_AVAILABLE = True
except Exception:
    LLM_AVAILABLE = False


SUPPORTED_UPLOAD_TYPES = ["json", "pdf", "docx", "png", "jpg", "jpeg"]


# -------------------------
# Helpers: state + json
# -------------------------
def _init_state():
    if "saved_candidate" not in st.session_state:
        st.session_state["saved_candidate"] = None
    if "saved_candidate_json" not in st.session_state:
        st.session_state["saved_candidate_json"] = ""
    if "candidate_editor_json" not in st.session_state:
        st.session_state["candidate_editor_json"] = st.session_state["saved_candidate_json"]
    if "candidate_upload_fingerprint" not in st.session_state:
        st.session_state["candidate_upload_fingerprint"] = None


def _load_json_from_text(text: str) -> dict | None:
    try:
        obj = json.loads(text)
        if not isinstance(obj, dict):
            return None
        return obj
    except Exception:
        return None


def _safe_list(v):
    return v if isinstance(v, list) else []


def _safe_str(v):
    return "" if v is None else str(v)


def _ensure_resume_shape(obj: dict) -> dict:
    obj = obj if isinstance(obj, dict) else {}
    obj.setdefault("name", "")
    obj.setdefault("email", "")
    obj.setdefault("phone", "")
    obj.setdefault("location", "")
    obj.setdefault("linkedin", "")
    obj.setdefault("github", "")
    obj.setdefault("portfolio", "")
    obj.setdefault("extra_links", [])
    obj.setdefault("education", [])
    obj.setdefault("experience", [])
    obj.setdefault("projects", [])
    obj.setdefault("skills", [])
    obj.setdefault("coursework", [])
    obj.setdefault("parser_metadata", {})
    return obj


# -------------------------
# OCR + parsing bridge
# -------------------------
def _ocr_image_to_text(file_bytes: bytes) -> str:
    from PIL import Image
    import pytesseract

    image = Image.open(io.BytesIO(file_bytes))
    if image.mode not in ("RGB", "L"):
        image = image.convert("RGB")
    return pytesseract.image_to_string(image)


def _parse_text_to_resume_json(text: str, input_method: str) -> tuple[dict | None, str | None]:
    if not text or not text.strip():
        return None, "No readable text found in uploaded file."

    try:
        from resume_parser import parse_resume_to_json
    except Exception as e:
        return None, f"Resume parser unavailable: {e}"

    parsed, conf = parse_resume_to_json(text)
    if not isinstance(parsed, dict):
        return None, "Parser returned invalid object."

    parsed.setdefault("parser_metadata", {})
    parsed["parser_metadata"].update(
        {
            "input_method": input_method,
            "raw_text_len": len(text),
            "rule_confidence": round(float(conf), 3),
        }
    )
    return parsed, None


def _convert_upload_to_candidate_json(file_name: str, file_bytes: bytes) -> tuple[dict | None, str | None]:
    lower_name = (file_name or "").lower()

    # JSON
    if lower_name.endswith(".json"):
        try:
            parsed = json.loads(file_bytes.decode("utf-8", errors="ignore"))
        except Exception as e:
            return None, f"Invalid JSON file: {e}"
        if not isinstance(parsed, dict):
            return None, "JSON must be an object at top-level."
        return parsed, None

    # PDF/DOCX (text extraction)
    if lower_name.endswith(".pdf") or lower_name.endswith(".docx"):
        try:
            from ingest import load_text
        except Exception as e:
            return None, f"File extraction unavailable: {e}"

        text, method = load_text(file_name, file_bytes)
        parsed, error = _parse_text_to_resume_json(text, method)
        if error:
            return None, error
        return parsed, None

    # Images via OCR
    if lower_name.endswith(".png") or lower_name.endswith(".jpg") or lower_name.endswith(".jpeg"):
        try:
            text = _ocr_image_to_text(file_bytes)
        except Exception as e:
            return None, f"Image OCR failed: {e}"

        parsed, error = _parse_text_to_resume_json(text, "image_ocr")
        if error:
            return None, error
        return parsed, None

    return None, "Unsupported file type. Use pdf/json/docx/png/jpg/jpeg."


# -------------------------
# Field editor UI
# -------------------------
def _render_resume_editor(resume: dict) -> dict:
    resume = _ensure_resume_shape(resume)

    st.subheader("Editable Parsed Fields")

    # Contact
    with st.expander("Contact", expanded=True):
        resume["name"] = st.text_input("Name", value=_safe_str(resume.get("name")))
        resume["email"] = st.text_input("Email", value=_safe_str(resume.get("email")))
        resume["phone"] = st.text_input("Phone", value=_safe_str(resume.get("phone")))
        resume["location"] = st.text_input("Location", value=_safe_str(resume.get("location")))
        resume["linkedin"] = st.text_input("LinkedIn", value=_safe_str(resume.get("linkedin")))
        resume["github"] = st.text_input("GitHub", value=_safe_str(resume.get("github")))
        resume["portfolio"] = st.text_input("Portfolio", value=_safe_str(resume.get("portfolio")))

        extra_links_text = st.text_area(
            "Extra links (one per line)",
            value="\n".join([_safe_str(x) for x in _safe_list(resume.get("extra_links"))]),
            height=90,
        )
        resume["extra_links"] = [x.strip() for x in extra_links_text.splitlines() if x.strip()]

    # Education
    with st.expander("Education", expanded=True):
        edu = _safe_list(resume.get("education"))

        if st.button("Add education"):
            edu.append(
                {
                    "institution": "",
                    "degree": "",
                    "major": "",
                    "gpa": "",
                    "graduation_date": "",
                    "courses": [],
                }
            )

        for i, e in enumerate(edu):
            st.markdown(f"**Education {i+1}**")
            c1, c2 = st.columns(2)
            e["institution"] = c1.text_input(
                f"Institution {i+1}", value=_safe_str(e.get("institution")), key=f"edu_inst_{i}"
            )
            e["degree"] = c2.text_input(
                f"Degree {i+1}", value=_safe_str(e.get("degree")), key=f"edu_deg_{i}"
            )

            c3, c4 = st.columns(2)
            e["major"] = c3.text_input(
                f"Major {i+1}", value=_safe_str(e.get("major")), key=f"edu_maj_{i}"
            )
            e["gpa"] = c4.text_input(
                f"GPA {i+1}", value=_safe_str(e.get("gpa")), key=f"edu_gpa_{i}"
            )

            e["graduation_date"] = st.text_input(
                f"Graduation date {i+1}", value=_safe_str(e.get("graduation_date")), key=f"edu_grad_{i}"
            )

            courses_text = st.text_area(
                f"Courses {i+1} (one per line)",
                value="\n".join([_safe_str(x) for x in _safe_list(e.get("courses"))]),
                height=70,
                key=f"edu_courses_{i}",
            )
            e["courses"] = [x.strip() for x in courses_text.splitlines() if x.strip()]

            if st.button(f"Remove education {i+1}", key=f"edu_rm_{i}"):
                edu.pop(i)
                st.rerun()

        resume["education"] = edu

    # Experience
    with st.expander("Experience", expanded=True):
        exp = _safe_list(resume.get("experience"))

        if st.button("Add experience"):
            exp.append(
                {
                    "company": "",
                    "title": "",
                    "location": "",
                    "start_date": "",
                    "end_date": "",
                    "employment_type": "UNKNOWN",
                    "bullets": [],
                }
            )

        for i, r in enumerate(exp):
            st.markdown(f"**Experience {i+1}**")
            c1, c2 = st.columns(2)
            r["company"] = c1.text_input(
                f"Company {i+1}", value=_safe_str(r.get("company")), key=f"exp_company_{i}"
            )
            r["title"] = c2.text_input(
                f"Role {i+1}", value=_safe_str(r.get("title")), key=f"exp_title_{i}"
            )

            c3, c4 = st.columns(2)
            r["location"] = c3.text_input(
                f"Location {i+1}", value=_safe_str(r.get("location")), key=f"exp_loc_{i}"
            )
            type_options = ["FT", "PT", "INT", "CONTRACT", "UNKNOWN"]
            current_type = _safe_str(r.get("employment_type", "UNKNOWN")).upper()
            if current_type not in type_options:
                current_type = "UNKNOWN"
            r["employment_type"] = c4.selectbox(
                f"Type {i+1}", type_options, index=type_options.index(current_type), key=f"exp_type_{i}"
            )

            c5, c6 = st.columns(2)
            r["start_date"] = c5.text_input(
                f"From (date) {i+1}", value=_safe_str(r.get("start_date")), key=f"exp_from_{i}"
            )
            r["end_date"] = c6.text_input(
                f"To (date or Present) {i+1}", value=_safe_str(r.get("end_date")), key=f"exp_to_{i}"
            )

            bullets_text = st.text_area(
                f"Bullets {i+1} (one per line)",
                value="\n".join([_safe_str(x) for x in _safe_list(r.get("bullets"))]),
                height=110,
                key=f"exp_bullets_{i}",
            )
            r["bullets"] = [x.strip() for x in bullets_text.splitlines() if x.strip()]

            if st.button(f"Remove experience {i+1}", key=f"exp_rm_{i}"):
                exp.pop(i)
                st.rerun()

        resume["experience"] = exp

    # Projects
    with st.expander("Projects", expanded=True):
        projs = _safe_list(resume.get("projects"))

        if st.button("Add project"):
            projs.append({"name": "", "link": "", "bullets": []})

        for i, p in enumerate(projs):
            st.markdown(f"**Project {i+1}**")
            c1, c2 = st.columns(2)
            p["name"] = c1.text_input(
                f"Project name {i+1}", value=_safe_str(p.get("name")), key=f"proj_name_{i}"
            )
            p["link"] = c2.text_input(
                f"Project link {i+1}", value=_safe_str(p.get("link")), key=f"proj_link_{i}"
            )

            bullets_text = st.text_area(
                f"Project bullets {i+1} (one per line)",
                value="\n".join([_safe_str(x) for x in _safe_list(p.get("bullets"))]),
                height=110,
                key=f"proj_bullets_{i}",
            )
            p["bullets"] = [x.strip() for x in bullets_text.splitlines() if x.strip()]

            if st.button(f"Remove project {i+1}", key=f"proj_rm_{i}"):
                projs.pop(i)
                st.rerun()

        resume["projects"] = projs

    # Skills
    with st.expander("Skills", expanded=True):
        skills_text = st.text_area(
            "Skills (comma or newline separated)",
            value="\n".join([_safe_str(x) for x in _safe_list(resume.get("skills"))]),
            height=120,
        )
        raw = []
        for line in skills_text.splitlines():
            raw.extend([x.strip() for x in line.split(",")])
        resume["skills"] = [x for x in raw if x]

    # Coursework
    with st.expander("Coursework", expanded=False):
        cw_text = st.text_area(
            "Coursework (comma or newline separated)",
            value="\n".join([_safe_str(x) for x in _safe_list(resume.get("coursework"))]),
            height=110,
        )
        raw = []
        for line in cw_text.splitlines():
            raw.extend([x.strip() for x in line.split(",")])
        resume["coursework"] = [x for x in raw if x]

    return resume


# -------------------------
# Main app
# -------------------------
def main():
    st.set_page_config(page_title="ATS Resume Match", layout="wide")
    _init_state()

    st.title("ATS Resume Match")

    # 1) Candidate
    st.header("1) Candidate profile")
    st.caption("Upload resume in pdf/json/docx/png/jpg/jpeg, or paste JSON below. Edit fields, apply edits, then save.")

    uploaded = st.file_uploader("Upload resume file", type=SUPPORTED_UPLOAD_TYPES, key="candidate_upload")
    if uploaded is not None:
        file_bytes = uploaded.getvalue()
        fingerprint = f"{uploaded.name}:{len(file_bytes)}"
        if st.session_state["candidate_upload_fingerprint"] != fingerprint:
            parsed, error = _convert_upload_to_candidate_json(uploaded.name, file_bytes)
            if error:
                st.error(error)
            else:
                normalized_json = json.dumps(parsed, indent=2)
                st.session_state["candidate_editor_json"] = normalized_json
                st.session_state["saved_candidate_json"] = normalized_json
                st.session_state["saved_candidate"] = parsed
                st.success(f"Converted {uploaded.name} to JSON and saved candidate profile.")
            st.session_state["candidate_upload_fingerprint"] = fingerprint
    else:
        st.session_state["candidate_upload_fingerprint"] = None

    candidate_json_text = st.text_area(
        "Parsed resume JSON",
        value=st.session_state["candidate_editor_json"],
        height=260,
        placeholder='{"name":"...", "experience":[...], "skills":[...]}',
    )
    st.session_state["candidate_editor_json"] = candidate_json_text

    # Field editor
    parsed_obj = _load_json_from_text(st.session_state["candidate_editor_json"])
    if parsed_obj is not None:
        edited_obj = _render_resume_editor(parsed_obj)
        if st.button("Apply edits to JSON"):
            st.session_state["candidate_editor_json"] = json.dumps(edited_obj, indent=2)
            st.success("Edits applied to JSON editor.")
    else:
        st.info("Paste valid JSON to enable field editor.")

    col_save, col_clear = st.columns([1, 1])

    with col_save:
        if st.button("Save candidate profile", type="primary"):
            obj = _load_json_from_text(st.session_state["candidate_editor_json"])
            if obj is None:
                st.error("Cannot save. JSON is invalid.")
            else:
                st.session_state["saved_candidate"] = obj
                normalized_json = json.dumps(obj, indent=2)
                st.session_state["saved_candidate_json"] = normalized_json
                st.session_state["candidate_editor_json"] = normalized_json
                st.success("Candidate profile saved.")

    with col_clear:
        if st.button("Clear saved candidate"):
            st.session_state["saved_candidate"] = None
            st.session_state["saved_candidate_json"] = ""
            st.session_state["candidate_editor_json"] = ""
            st.session_state["candidate_upload_fingerprint"] = None
            st.success("Cleared.")

    if st.session_state["saved_candidate"] is None:
        st.info("No candidate saved yet.")
    else:
        st.success("Saved candidate is ready.")
        with st.expander("Saved candidate JSON (preview)"):
            st.json(st.session_state["saved_candidate"])

    st.divider()

    # 2) JD
    st.header("2) Job description")
    jd_keys = list(SAMPLE_JDS.keys()) if isinstance(SAMPLE_JDS, dict) else []
    jd_choice = st.selectbox("Select sample JD", ["(Paste your own)"] + jd_keys)

    default_jd = ""
    if jd_choice != "(Paste your own)" and isinstance(SAMPLE_JDS, dict):
        default_jd = SAMPLE_JDS.get(jd_choice, "")

    jd_text = st.text_area("Paste JD", value=default_jd, height=220)

    st.divider()

    # 3) Analyze
    st.header("3) Analyze")

    if st.button("Analyze match", type="primary"):
        resume_json = st.session_state["saved_candidate"]
        if resume_json is None:
            fallback = _load_json_from_text(st.session_state["candidate_editor_json"])
            if fallback is None:
                st.warning("Save candidate profile first.")
                st.stop()
            resume_json = fallback
            st.session_state["saved_candidate"] = fallback
            st.session_state["saved_candidate_json"] = json.dumps(fallback, indent=2)
            st.info("Using candidate JSON from editor.")

        if not jd_text.strip():
            st.warning("Paste a job description first.")
            st.stop()

        score = compute_match(resume_json, jd_text)

        st.subheader("Results")
        st.metric("ATS Match %", f"{score:.2f}%")

        if LLM_AVAILABLE:
            with st.expander("Explain score (LLM, optional)"):
                if st.button("Generate explanation"):
                    try:
                        explanation = explain_match(resume_json, jd_text)
                        st.write(explanation)
                    except Exception as e:
                        st.error(f"LLM explanation failed: {e}")
        else:
            st.caption("LLM explanation not available (llm_explain.py not found or dependencies missing).")

    with st.expander("Debug: session keys"):
        st.write(list(st.session_state.keys()))


if __name__ == "__main__":
    main()