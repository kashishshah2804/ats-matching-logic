from __future__ import annotations
import re
from typing import Dict, List, Tuple, Optional

from rapidfuzz import fuzz
from schema import ParsedResume, ExperienceItem, EducationItem, ProjectItem
from preprocess import normalize_text

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(r"(\+?\d[\d\s().-]{8,}\d)")
LINK_RE = re.compile(r"(https?://\S+|www\.\S+)", re.IGNORECASE)

BULLET_START_RE = re.compile(r"^\s*(?:[-*+•]|(?:\d+[\.\)]))\s+")
ALLCAPS_RE = re.compile(r"^[A-Z][A-Z\s&/]{3,}$")

HEADINGS = {
    "experience": {
        "experience","work experience","professional experience","employment",
        "technical experience","industry experience","work history","career history",
        "professional history"
    },
    "projects": {
        "projects","technical projects","selected projects","project experience","academic projects",
        "personal projects","key projects"
    },
    "education": {
        "education","academics","academic background","education background","qualifications"
    },
    "skills": {
        "skills","technical skills","tools","technologies","core skills","skill set","tech stack"
    },
    "coursework": {"coursework","relevant coursework","relevant courses","courses"},
}

MONTHS = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*"
DATE_RANGE_RE = re.compile(
    rf"(?P<start>(?:{MONTHS}\s+\d{{4}}|\d{{1,2}}[/-]\d{{2,4}}|\d{{4}}))\s*"
    rf"(?:to|–|—|-)\s*"
    rf"(?P<end>(?:present|current|now|{MONTHS}\s+\d{{4}}|\d{{1,2}}[/-]\d{{2,4}}|\d{{4}}))",
    re.IGNORECASE
)

PROJECT_TITLE_RE = re.compile(r"^[A-Za-z0-9].*\s\|\s.+$")
SKILL_LINE_RE = re.compile(r"^\s*([A-Za-z &/]+)\s*:\s*(.+)$")
US_STATE_RE = re.compile(r"^(?:AL|AK|AZ|AR|CA|CO|CT|DC|DE|FL|GA|HI|IA|ID|IL|IN|KS|KY|LA|MA|MD|ME|MI|MN|MO|MS|MT|NC|ND|NE|NH|NJ|NM|NV|NY|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VA|VT|WA|WI|WV|WY)$")
TITLE_WORD_RE = re.compile(r"^[A-Z][a-z]+(?:[-'][A-Za-z]+)?$")
COMPANY_SUFFIXES = {
    "inc", "llc", "ltd", "corp", "corporation", "company", "co", "group", "partners",
    "ventures", "labs", "lab", "technologies", "technology", "systems", "solutions",
    "consulting", "services", "university", "college", "institute", "school", "research",
    "center", "centre", "foundation", "associates", "studio",
}
ACTION_VERB_START_RE = re.compile(
    r"^(?:architected|built|constructed|collaborated|created|delivered|designed|developed|engineered|evaluated|executed|improved|implemented|launched|led|optimized|processed|streamlined|trained|transformed|worked)\b",
    re.IGNORECASE,
)
ROLE_HINT_RE = re.compile(
    r"\b(engineer|developer|scientist|analyst|manager|intern|researcher|consultant|specialist|associate|lead|architect|director|officer|coordinator)\b",
    re.IGNORECASE,
)

INSTITUTION_CUES = re.compile(r"\b(university|college|school|institute|academy|polytechnic)\b", re.IGNORECASE)
DEGREE_CUES = re.compile(r"\b(bachelor|master|phd|doctor|b\.?tech|m\.?tech|b\.?s|m\.?s|mba)\b", re.IGNORECASE)
GPA_CUE = re.compile(r"\bgpa\b", re.IGNORECASE)

def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip()).lower()

def _is_bullet(line: str) -> bool:
    return bool(BULLET_START_RE.match(line or ""))

def _is_heading(line: str) -> Tuple[bool, str]:
    raw = (line or "").strip()
    if not raw:
        return False, ""
    cand = raw.rstrip(":").strip()
    key = _norm(cand)
    key_words = set(re.findall(r"[a-z]+", key))

    # Prefer exact normalized heading matches first (e.g., "project experience").
    for sec, names in HEADINGS.items():
        for n in names:
            if key == n:
                return True, sec

    def best_section_match(threshold: int) -> Tuple[bool, str]:
        best_sec = ""
        best_score = -1
        best_name_len = -1
        for sec, names in HEADINGS.items():
            for n in names:
                n_words = re.findall(r"[a-z]+", n)
                if len(n_words) == 1:
                    # Avoid fuzzy false positives like "deployment" ~ "employment".
                    if key == n:
                        score = 100
                    elif n_words[0] in key_words:
                        score = 96
                    else:
                        score = 0
                else:
                    score = fuzz.partial_ratio(key, n)
                if score < threshold:
                    continue
                # Tie-break by longer canonical heading name to avoid generic captures
                # such as "experience" winning over "project experience".
                if (score > best_score) or (score == best_score and len(n) > best_name_len):
                    best_score = score
                    best_name_len = len(n)
                    best_sec = sec
        return (best_score >= threshold), best_sec

    if len(cand) <= 60 and ALLCAPS_RE.match(cand):
        ok, sec = best_section_match(92)
        if ok:
            return True, sec

    ok, sec = best_section_match(92)
    if ok:
        return True, sec

    if raw.endswith(":"):
        ok, sec = best_section_match(92)
        if ok:
            return True, sec

    return False, ""

def _split_sections(text: str) -> Dict[str, str]:
    lines = [l.rstrip() for l in (text or "").splitlines()]
    current = "other"
    buckets: Dict[str, List[str]] = {"other": []}

    for line in lines:
        is_h, sec = _is_heading(line)
        if is_h:
            current = sec
            buckets.setdefault(current, [])
            continue
        buckets.setdefault(current, []).append(line)

    return {k: "\n".join(v).rstrip() for k, v in buckets.items()}

def _extract_contact_and_name(text: str) -> Dict[str, object]:
    out: Dict[str, object] = {}
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]

    name = None
    for l in lines[:12]:
        if EMAIL_RE.search(l) or PHONE_RE.search(l):
            continue
        is_h, _ = _is_heading(l)
        if is_h:
            break
        if len(l) <= 60 and ("|" not in l) and re.fullmatch(r"[A-Za-z][A-Za-z .'-]{1,58}", l):
            name = l.strip()
            break
    if name:
        out["name"] = name

    em = EMAIL_RE.search(text or "")
    if em:
        out["email"] = em.group(0).strip()

    ph = PHONE_RE.search(text or "")
    if ph:
        out["phone"] = ph.group(0).strip()

    links = LINK_RE.findall(text or "")
    links = [l.strip().rstrip(").,") for l in links if l.strip()]
    if links:
        linkedin = None
        github = None
        portfolio = None
        extra = []
        for l in links:
            ll = l.lower()
            if "linkedin" in ll and linkedin is None:
                linkedin = l
            elif "github" in ll and github is None:
                github = l
            elif portfolio is None and ("portfolio" in ll or "vercel" in ll or "netlify" in ll):
                portfolio = l
            else:
                extra.append(l)
        out["linkedin"] = linkedin
        out["github"] = github
        out["portfolio"] = portfolio
        out["extra_links"] = extra

    return out

def _parse_projects(section_text: str) -> List[ProjectItem]:
    lines = [l.strip() for l in (section_text or "").splitlines() if l.strip()]
    items: List[ProjectItem] = []
    cur_title: Optional[str] = None
    cur_link: Optional[str] = None
    cur_bullets: List[str] = []
    cur_buffer: List[str] = []

    def flush():
        nonlocal cur_title, cur_link, cur_bullets, cur_buffer
        if cur_title:
            bullets = cur_bullets[:]
            if not bullets:
                # fallback: treat non-bullet lines as bullets
                bullets = [x for x in cur_buffer if x and len(x) > 6][:8]
            items.append(ProjectItem(name=cur_title, link=cur_link, bullets=bullets))
        cur_title, cur_link, cur_bullets, cur_buffer = None, None, [], []

    def is_project_title(l: str) -> bool:
        if _is_bullet(l):
            return False
        if PROJECT_TITLE_RE.match(l):
            return True
        # Plain-title format: short non-bullet line before bullets.
        if len(l) <= 110 and not DATE_RANGE_RE.search(l):
            return True
        return False

    for idx, l in enumerate(lines):
        nxt = lines[idx + 1] if idx + 1 < len(lines) else ""
        plain_title_before_bullets = (not cur_bullets) and (not _is_bullet(l)) and _is_bullet(nxt) and (len(l) <= 110)
        if is_project_title(l) and (PROJECT_TITLE_RE.match(l) or plain_title_before_bullets):
            flush()
            cur_title = l.rstrip(":").strip()
            if "http" in l.lower() or "www." in l.lower():
                cur_link = l
            continue

        if cur_title is None:
            # If we didn't detect title but see a pipe, start
            if "|" in l and not _is_bullet(l):
                cur_title = l.rstrip(":").strip()
                continue

        if _is_bullet(l):
            if cur_title is None:
                cur_title = "Project"
            cur_bullets.append(BULLET_START_RE.sub("", l).strip())
        else:
            if cur_bullets:
                # Wrapped continuation of previous bullet in flattened PDF text.
                cur_bullets[-1] = (cur_bullets[-1].rstrip() + " " + l.strip()).strip()
                continue
            # if we've already collected bullets and we see a non-bullet title-like line, start new project
            if cur_bullets and (PROJECT_TITLE_RE.match(l) or ("|" in l and len(l) < 90)):
                flush()
                cur_title = l.rstrip(":").strip()
            else:
                cur_buffer.append(l)

    flush()
    return items

def _parse_experience(section_text: str) -> List[ExperienceItem]:
    lines = [l.strip() for l in (section_text or "").splitlines() if l.strip()]
    items: List[ExperienceItem] = []
    i = 0

    def looks_like_company_header(l: str, next_line: Optional[str] = None, next_next_line: Optional[str] = None) -> bool:
        if not l:
            return False
        if re.match(r"^[a-z]", l):
            return False
        if _is_bullet(l):
            return False
        if DATE_RANGE_RE.search(l):
            return False
        if ACTION_VERB_START_RE.match(l):
            return False
        is_h, _ = _is_heading(l)
        if is_h:
            return False
        has_state_cue = bool(re.search(r",\s*[A-Z]{2}\b", l) or re.search(r"\b[A-Z]{2}\b$", l))
        if ROLE_HINT_RE.search(l) and not has_state_cue:
            return False
        # strong cue: ", ST" state
        if re.search(r",\s*[A-Z]{2}\b", l):
            return True
        # medium cue: ends with state code or country abbreviation
        if re.search(r"\b[A-Z]{2}\b$", l):
            return True
        tokens = re.findall(r"[A-Za-z][A-Za-z&/.-]*", l)
        org_like = bool(tokens) and all(
            TITLE_WORD_RE.fullmatch(tok) or tok.isupper() or tok.lower() in {"and", "of", "the", "for", "&"}
            for tok in tokens
        )
        # fallback: company line often followed by title/date or date line
        if next_line and DATE_RANGE_RE.search(next_line) and (not ROLE_HINT_RE.search(l)) and org_like:
            return True
        if (
            next_line
            and next_next_line
            and (not _is_bullet(next_line))
            and DATE_RANGE_RE.search(next_next_line)
            and (not re.search(r",\s*[A-Z]{2}\b", next_line))
            and (not re.search(r"\b[A-Z]{2}\b$", next_line))
            and org_like
        ):
            return True
        return False

    def _cleanup_title(s: str) -> Optional[str]:
        if not s:
            return None
        t = re.sub(r"[|•]+", " ", s)
        t = re.sub(r"\s+", " ", t).strip(" -–—|")
        return t or None

    def _is_locationish(s: str) -> bool:
        if not s:
            return False
        ss = s.strip()
        if US_STATE_RE.fullmatch(ss.upper()):
            return True
        if re.search(r",\s*[A-Z]{2}\b", ss):
            return True
        return False

    def split_company_location(l: str) -> Tuple[str, Optional[str]]:
        s = l.strip()
        if not s:
            return "", None

        # Delimited format: "Company | City, ST" or "Company - City, ST"
        m_delim = re.match(r"^(?P<company>.+?)\s*(?:\||\s[-–—]\s)\s*(?P<loc>[^|]+,\s*[A-Z]{2})$", s)
        if m_delim:
            return m_delim.group("company").strip(), m_delim.group("loc").strip()

        # Comma format. If trailing token is a US state, try to carve city out of the left side.
        if "," in s:
            left, right = [x.strip() for x in s.rsplit(",", 1)]
            if US_STATE_RE.fullmatch(right.upper()):
                tokens = left.split()
                if len(tokens) >= 2:
                    # Prefer a 2-word city if both tokens look like city words.
                    if len(tokens) >= 3 and TITLE_WORD_RE.fullmatch(tokens[-2]) and TITLE_WORD_RE.fullmatch(tokens[-1]):
                        company_guess = " ".join(tokens[:-2]).strip()
                        city_guess = " ".join(tokens[-2:]).strip()
                        if company_guess and tokens[-2].lower() not in COMPANY_SUFFIXES and tokens[-1].lower() not in COMPANY_SUFFIXES:
                            return company_guess, f"{city_guess}, {right.upper()}"
                    # Otherwise, try a 1-word city at the end.
                    if TITLE_WORD_RE.fullmatch(tokens[-1]) and tokens[-1].lower() not in COMPANY_SUFFIXES:
                        company_guess = " ".join(tokens[:-1]).strip()
                        if company_guess:
                            return company_guess, f"{tokens[-1]}, {right.upper()}"
                return left, right.upper()
            # Country-like tail: split trailing city from company if possible.
            if re.fullmatch(r"[A-Za-z][A-Za-z .'-]{1,30}", right):
                tokens = left.split()
                if len(tokens) >= 2 and TITLE_WORD_RE.fullmatch(tokens[-1]) and tokens[-1].lower() not in COMPANY_SUFFIXES:
                    company_guess = " ".join(tokens[:-1]).strip()
                    if company_guess:
                        return company_guess, f"{tokens[-1]}, {right}"
            return left, right

        return s, None

    while i < len(lines):
        nxt = lines[i + 1] if i + 1 < len(lines) else None
        nxt2 = lines[i + 2] if i + 2 < len(lines) else None
        if not looks_like_company_header(lines[i], nxt, nxt2):
            i += 1
            continue

        company_line = lines[i]
        company, location = split_company_location(company_line)
        title = None
        start = None
        end = None
        bullets: List[str] = []

        # next line often contains title and date range
        if i + 1 < len(lines):
            nxt = lines[i + 1]
            m = DATE_RANGE_RE.search(nxt)
            if m and not _is_bullet(nxt):
                start, end = m.group("start").strip(), m.group("end").strip()
                title = _cleanup_title(DATE_RANGE_RE.sub("", nxt))
                i += 2
            else:
                # title line then date line
                nxt2 = lines[i + 2] if i + 2 < len(lines) else None
                if not _is_bullet(nxt) and not looks_like_company_header(nxt, nxt2, lines[i + 3] if i + 3 < len(lines) else None):
                    title = nxt.strip()
                    i += 2
                    if i < len(lines) and not _is_bullet(lines[i]):
                        m2 = DATE_RANGE_RE.search(lines[i])
                        if m2:
                            start, end = m2.group("start").strip(), m2.group("end").strip()
                            i += 1
                else:
                    i += 1
        else:
            i += 1

        # Some resumes put location on a separate line after title/date.
        if i < len(lines) and not _is_bullet(lines[i]) and location is None and _is_locationish(lines[i]):
            location = lines[i].strip()
            i += 1

        # collect bullets until next company header
        while i < len(lines) and not looks_like_company_header(
            lines[i],
            lines[i + 1] if i + 1 < len(lines) else None,
            lines[i + 2] if i + 2 < len(lines) else None,
        ):
            l = lines[i]
            is_h, sec = _is_heading(l)
            if is_h and sec != "experience":
                break
            if _is_bullet(l):
                bullets.append(BULLET_START_RE.sub("", l).strip())
            elif DATE_RANGE_RE.search(l) and (start is None or end is None):
                m3 = DATE_RANGE_RE.search(l)
                if m3:
                    start, end = m3.group("start").strip(), m3.group("end").strip()
                    possible_title = _cleanup_title(DATE_RANGE_RE.sub("", l))
                    if possible_title and not title:
                        title = possible_title
            elif bullets:
                # If markers were lost, action-verb lines are likely separate bullets.
                if ACTION_VERB_START_RE.match(l):
                    bullets.append(l.strip())
                else:
                    # Preserve wrapped continuation lines that lost bullet markers.
                    bullets[-1] = (bullets[-1].rstrip() + " " + l.strip()).strip()
            elif l and len(l) > 8:
                # Fallback for resumes where bullets were flattened and markers were lost.
                bullets.append(l.strip())
            i += 1

        items.append(ExperienceItem(
            company=company or None,
            title=_cleanup_title(title) if title else None,
            location=location,
            start_date=start,
            end_date=end,
            employment_type="UNKNOWN",
            bullets=bullets
        ))

    return items

def _parse_education(section_text: str) -> List[EducationItem]:
    lines = [l.strip() for l in (section_text or "").splitlines() if l.strip()]
    items: List[EducationItem] = []
    cur: Optional[EducationItem] = None
    course_mode = False

    def flush():
        nonlocal cur, course_mode
        if cur:
            items.append(cur)
        cur = None
        course_mode = False

    for l in lines:
        is_h, sec = _is_heading(l)
        if is_h and sec != "education":
            flush()
            continue

        if re.search(r"\bcoursework\b|\brelevant courses\b|\bcourses\b", l, flags=re.IGNORECASE):
            course_mode = True
            continue

        # new institution line
        if INSTITUTION_CUES.search(l) and not _is_bullet(l):
            flush()
            cur = EducationItem(institution=l.rstrip(":").strip())
            continue

        # new degree line
        if DEGREE_CUES.search(l) and not _is_bullet(l):
            if cur is None:
                cur = EducationItem()
            # if this looks like a separate degree while current already has degree, start new item
            if cur.degree:
                flush()
                cur = EducationItem()
            cur.degree = l.strip()
            # extract GPA
            if GPA_CUE.search(l):
                m = re.search(r"gpa\s*[-:]\s*([0-9.]+)", l, flags=re.IGNORECASE)
                if m:
                    cur.gpa = m.group(1)
            continue

        # in course mode
        if course_mode:
            if cur is None:
                cur = EducationItem()
            parts = [p.strip() for p in re.split(r"[•,;/]+", l) if p.strip()]
            cur.courses.extend(parts)
            continue

        # otherwise attach as major or grad date if present
        if cur is None:
            # if we see education like line without cues, create but keep low confidence later
            cur = EducationItem()
        ll = l.lower()
        if "major" in ll or "concentration" in ll:
            cur.major = l
        elif "gpa" in ll and not cur.gpa:
            cur.gpa = l
        elif re.search(r"\b(19|20)\d{2}\b", l) and len(l) <= 40:
            cur.graduation_date = l
        else:
            # if degree not set, treat this as institution fallback
            if not cur.institution and not cur.degree:
                cur.institution = l

    flush()
    # de-dup courses
    for it in items:
        seen = set()
        cleaned = []
        for c in it.courses:
            k = c.lower()
            if k not in seen:
                seen.add(k)
                cleaned.append(c)
        it.courses = cleaned
    return items

def _parse_skills(section_text: str) -> List[str]:
    lines = [l.strip() for l in (section_text or "").splitlines() if l.strip()]
    out: List[str] = []
    seen = set()
    for l in lines:
        m = SKILL_LINE_RE.match(l)
        if m:
            items = [x.strip() for x in re.split(r"[,•;/]+", m.group(2)) if x.strip()]
        else:
            items = [x.strip() for x in re.split(r"[,•;/]+", l) if x.strip()]
        for it in items:
            if 2 <= len(it) <= 60:
                k = it.lower()
                if k not in seen:
                    seen.add(k)
                    out.append(it)
    return out

def parse_resume_to_json(text: str) -> Tuple[dict, float]:
    # Normalize text layout first
    norm_text = normalize_text(text or "")
    sections = _split_sections(norm_text)
    contact = _extract_contact_and_name(norm_text)

    exp = _parse_experience(sections.get("experience", ""))
    edu = _parse_education(sections.get("education", ""))
    pro = _parse_projects(sections.get("projects", ""))
    skills = _parse_skills(sections.get("skills", ""))
    coursework = _parse_skills(sections.get("coursework", ""))

    parsed = ParsedResume(
        name=contact.get("name"),
        email=contact.get("email"),
        phone=contact.get("phone"),
        location=None,
        linkedin=contact.get("linkedin"),
        github=contact.get("github"),
        portfolio=contact.get("portfolio"),
        extra_links=contact.get("extra_links", []) if isinstance(contact.get("extra_links"), list) else [],
        experience=exp,
        education=edu,
        projects=pro,
        skills=skills,
        coursework=coursework,
        parser_metadata={
            "sections_found": [k for k, v in sections.items() if (v or "").strip()],
            "raw_text_len": len(text or ""),
            "normalized_text_len": len(norm_text or ""),
        }
    )

    # Confidence: prioritize correct segmentation
    score = 0.0
    score += 0.15 if contact.get("email") else 0.0
    score += 0.10 if contact.get("phone") else 0.0
    score += 0.10 if contact.get("name") else 0.0
    score += 0.20 if len(exp) >= 1 else 0.0
    score += 0.10 if len(exp) >= 2 else 0.0
    score += 0.10 if len(exp) >= 3 else 0.0
    score += 0.12 if len(edu) >= 1 else 0.0
    score += 0.08 if len(edu) >= 2 else 0.0
    score += 0.06 if len(pro) >= 1 else 0.0
    score += 0.06 if len(pro) >= 2 else 0.0
    score += 0.08 if len(skills) >= 12 else 0.0

    conf = max(0.0, min(1.0, score))

    # Field-level confidence hints (for UI highlight)
    field_conf = {
        "name": 0.9 if contact.get("name") else 0.2,
        "email": 0.95 if contact.get("email") else 0.2,
        "phone": 0.9 if contact.get("phone") else 0.2,
        "experience_items": min(1.0, len(exp) / 3.0) if exp else 0.1,
        "education_items": min(1.0, len(edu) / 2.0) if edu else 0.1,
        "project_items": min(1.0, len(pro) / 3.0) if pro else 0.1,
        "skills_items": min(1.0, len(skills) / 15.0) if skills else 0.1,
    }
    parsed.parser_metadata["field_confidence"] = field_conf

    return parsed.model_dump(), conf
