# matcher.py

import re
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

def build_evidence_text(resume_json: dict) -> str:
    parts = []

    parts.extend(resume_json.get("skills", []))
    parts.extend(resume_json.get("coursework", []))

    for exp in resume_json.get("experience", []):
        parts.append(exp.get("title", ""))
        parts.extend(exp.get("bullets", []))

    for proj in resume_json.get("projects", []):
        parts.append(proj.get("name", ""))
        parts.extend(proj.get("bullets", []))

    return "\n".join([p for p in parts if p])


def extract_requirements_from_jd(jd_text: str):
    lines = jd_text.split("\n")
    reqs = []

    for line in lines:
        line = line.strip()
        if len(line) > 5:
            reqs.append(line.lower())

    return reqs


def compute_match(resume_json: dict, jd_text: str):
    resume_text = build_evidence_text(resume_json).lower()
    jd_requirements = extract_requirements_from_jd(jd_text)

    if not jd_requirements:
        return 0.0

    matched = 0
    for req in jd_requirements:
        if any(word in resume_text for word in req.split()):
            matched += 1

    coverage_score = matched / len(jd_requirements)

    vectorizer = TfidfVectorizer()
    tfidf = vectorizer.fit_transform([resume_text, jd_text])
    semantic_score = cosine_similarity(tfidf[0:1], tfidf[1:2])[0][0]

    final_score = (0.7 * coverage_score) + (0.3 * semantic_score)

    return round(final_score * 100, 2)