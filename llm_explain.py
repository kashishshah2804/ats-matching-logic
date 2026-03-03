# llm_explain.py

import requests

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL = "llama3.1"

def explain_match(resume_json: dict, jd_text: str):
    prompt = f"""
You are an ATS evaluator.
Explain how well this resume matches the job.

Resume JSON:
{resume_json}

Job Description:
{jd_text}

Give:
1) Strengths
2) Missing areas
3) Improvement suggestions
"""

    response = requests.post(
        OLLAMA_URL,
        json={
            "model": MODEL,
            "prompt": prompt,
            "stream": False
        }
    )
    response.raise_for_status()
    return response.json()["response"]