import json
import logging
import os
from functools import lru_cache

import PyPDF2
import docx
from dotenv import load_dotenv
from openai import OpenAI, OpenAIError

load_dotenv()
logger = logging.getLogger(__name__)

MAX_CV_CHARS = 8000

SCORE_WEIGHTS = {
    "skills_match": 0.4,
    "experience_match": 0.3,
    "education_match": 0.15,
    "overall_fit": 0.15,
}

VALID_RECOMMENDATIONS = {"shortlist", "maybe", "reject"}

_SCORE_TEXT_FIELDS = (
    "jd_requirements",
    "jd_requirements_translation",
    "cv_evidence",
    "cv_evidence_translation",
    "gaps",
    "gaps_translation",
    "reason",
)


@lru_cache(maxsize=1)
def build_client() -> tuple[OpenAI, str]:
    """Create an LLM client from environment configuration (cached per process)."""
    deepseek_api_key = os.getenv("DEEPSEEK_API_KEY")
    openai_api_key = os.getenv("OPENAI_API_KEY")
    base_url = os.getenv("LLM_BASE_URL")

    if deepseek_api_key:
        client = OpenAI(
            api_key=deepseek_api_key,
            base_url=base_url or "https://api.deepseek.com",
            max_retries=3,
        )
        return client, os.getenv("LLM_MODEL", "deepseek-chat")

    if openai_api_key:
        client = OpenAI(
            api_key=openai_api_key,
            base_url=base_url,
            max_retries=3,
        )
        return client, os.getenv("LLM_MODEL", "gpt-4o-mini")

    raise RuntimeError(
        "Missing API key. Set DEEPSEEK_API_KEY for DeepSeek or OPENAI_API_KEY for OpenAI."
    )


def parse_cv(file) -> str:
    """Extract raw text from PDF or DOCX. Raises ValueError with a recruiter-friendly message."""
    name = file.name.lower()
    if name.endswith(".pdf"):
        try:
            reader = PyPDF2.PdfReader(file)
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        except Exception as exc:
            raise ValueError(f"Không đọc được PDF: {exc}") from exc
        if not text.strip():
            raise ValueError(
                "PDF không chứa text (có thể là bản scan ảnh). Hệ thống chưa bật OCR — "
                "hãy export lại CV dưới dạng text-based PDF hoặc DOCX."
            )
        return text
    if name.endswith(".docx"):
        try:
            doc = docx.Document(file)
            text = "\n".join(p.text for p in doc.paragraphs)
        except Exception as exc:
            raise ValueError(f"Không đọc được DOCX: {exc}") from exc
        if not text.strip():
            raise ValueError("DOCX không chứa text.")
        return text
    raise ValueError(f"Định dạng file không hỗ trợ: {file.name}")


def _call_llm_json(messages: list[dict], context: str) -> dict:
    """Call the LLM with JSON response format. Wraps errors with operation context."""
    client, model_name = build_client()
    try:
        resp = client.chat.completions.create(
            model=model_name,
            response_format={"type": "json_object"},
            messages=messages,
            temperature=0,
        )
    except OpenAIError as exc:
        raise RuntimeError(f"Gọi LLM lỗi ({context}): {exc}") from exc

    raw = resp.choices[0].message.content or ""
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        snippet = raw[:200].replace("\n", " ")
        raise RuntimeError(
            f"LLM trả về JSON không hợp lệ ({context}): {snippet}..."
        ) from exc


def validate_profile(profile: dict) -> dict:
    """Coerce the extracted profile into the expected shape with safe defaults."""
    if not isinstance(profile, dict):
        profile = {}
    defaults = {
        "name": "",
        "email": "",
        "phone": "",
        "education": [],
        "experience": [],
        "skills": [],
        "total_years_experience": 0,
        "summary": "",
    }
    for key, default in defaults.items():
        if profile.get(key) is None:
            profile[key] = default
    for list_key in ("education", "experience", "skills"):
        if not isinstance(profile[list_key], list):
            profile[list_key] = []
    try:
        profile["total_years_experience"] = float(profile["total_years_experience"])
    except (TypeError, ValueError):
        profile["total_years_experience"] = 0
    return profile


def validate_scores(scores: dict) -> dict:
    """Coerce scoring output and compute final_score in Python (don't trust LLM arithmetic)."""
    if not isinstance(scores, dict):
        scores = {}
    for key in SCORE_WEIGHTS:
        item = scores.get(key)
        if not isinstance(item, dict):
            item = {}
        try:
            score = float(item.get("score", 0))
        except (TypeError, ValueError):
            score = 0.0
        item["score"] = max(0.0, min(10.0, score))
        for field in _SCORE_TEXT_FIELDS:
            value = item.get(field)
            item[field] = value if isinstance(value, str) else ("" if value is None else str(value))
        scores[key] = item

    final = sum(scores[key]["score"] * weight for key, weight in SCORE_WEIGHTS.items()) * 10
    scores["final_score"] = round(final, 1)

    if scores.get("recommendation") not in VALID_RECOMMENDATIONS:
        scores["recommendation"] = "maybe"

    if not isinstance(scores.get("summary"), str):
        scores["summary"] = ""

    return scores


def extract_profile(cv_text: str) -> dict:
    """Use LLM to extract a structured profile from CV text."""
    raw = _call_llm_json(
        messages=[
            {
                "role": "system",
                "content": (
                    "Extract candidate info from CV. Return JSON with: name, email, phone, "
                    "education (list of {degree, school, year}), experience (list of "
                    "{title, company, duration_months, description}), skills (list), "
                    "total_years_experience (number), summary (2 sentences)."
                ),
            },
            {"role": "user", "content": cv_text[:MAX_CV_CHARS]},
        ],
        context="extract_profile",
    )
    return validate_profile(raw)


def score_candidate(profile: dict, job_description: str) -> dict:
    """Score the candidate against the JD. final_score is computed in Python from sub-scores."""
    system_prompt = """Bạn là recruiter kỹ tính. Hãy chấm ứng viên so với JD và trả lời hoàn toàn bằng tiếng Việt, cụ thể, có dẫn chiếu rõ ràng giữa CV và JD.

Quy tắc:
- Không nhận xét chung chung.
- Mỗi tiêu chí phải nêu rõ JD đang yêu cầu gì.
- Phải nêu rõ trong CV có những gì liên quan đến tiêu chí đó.
- Phải chỉ ra phần nào thiếu, yếu, hoặc không khớp.
- Nếu CV không thể hiện thông tin thì nói rõ là "CV không thể hiện".
- Không bịa kinh nghiệm hoặc kỹ năng không có trong CV/JD.
- Điểm 0-10 phải phản ánh đúng mức độ khớp.
- recommendation chỉ được là "shortlist", "maybe", hoặc "reject".
- Nếu phần JD hoặc CV mà bạn viện dẫn đang là tiếng Anh, hãy giữ nguyên câu gốc ở trường chính và thêm bản dịch tiếng Việt ở trường `translation`.
- Nếu nội dung gốc đã là tiếng Việt thì `translation` để chuỗi rỗng.

Return JSON (KHÔNG cần tính final_score — hệ thống sẽ tự tính từ các điểm thành phần):
{
  "skills_match": {"score": 0-10, "jd_requirements": "...", "jd_requirements_translation": "...", "cv_evidence": "...", "cv_evidence_translation": "...", "gaps": "...", "gaps_translation": "...", "reason": "kết luận ngắn"},
  "experience_match": {"score": 0-10, "jd_requirements": "...", "jd_requirements_translation": "...", "cv_evidence": "...", "cv_evidence_translation": "...", "gaps": "...", "gaps_translation": "...", "reason": "kết luận ngắn"},
  "education_match": {"score": 0-10, "jd_requirements": "...", "jd_requirements_translation": "...", "cv_evidence": "...", "cv_evidence_translation": "...", "gaps": "...", "gaps_translation": "...", "reason": "kết luận ngắn"},
  "overall_fit": {"score": 0-10, "jd_requirements": "...", "jd_requirements_translation": "...", "cv_evidence": "...", "cv_evidence_translation": "...", "gaps": "...", "gaps_translation": "...", "reason": "kết luận ngắn"},
  "recommendation": "shortlist" or "maybe" or "reject",
  "summary": "Đánh giá tổng hợp 2-4 câu bằng tiếng Việt, nêu rõ vì sao phù hợp hoặc không phù hợp"
}"""
    raw = _call_llm_json(
        messages=[
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": (
                    f"JOB DESCRIPTION:\n{job_description}\n\n"
                    f"CANDIDATE PROFILE:\n{json.dumps(profile, ensure_ascii=False)}"
                ),
            },
        ],
        context="score_candidate",
    )
    return validate_scores(raw)


def process_cv(file, job_description: str) -> dict:
    """Full pipeline: parse → extract → score. Returns {error,...} on failure."""
    try:
        raw_text = parse_cv(file)
    except ValueError as exc:
        return {"error": str(exc), "file_name": file.name}

    warnings = []
    if len(raw_text) > MAX_CV_CHARS:
        warnings.append(
            f"CV dài {len(raw_text)} ký tự, chỉ phân tích {MAX_CV_CHARS} ký tự đầu — "
            "phần cuối CV có thể bị bỏ qua."
        )

    try:
        profile = extract_profile(raw_text)
        scores = score_candidate(profile, job_description)
    except (RuntimeError, OpenAIError) as exc:
        return {"error": str(exc), "file_name": file.name}

    result = {"profile": profile, "scores": scores, "file_name": file.name}
    if warnings:
        result["warnings"] = warnings
    return result
