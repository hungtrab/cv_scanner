# AI CV Scanner — Architecture & Workflow Design

## System Overview

```
┌────────────────────────────────────────────────────────────────┐
│                        FRONTEND (Streamlit)                      │
│  ┌──────────┐  ┌──────────────┐  ┌───────────────────────┐    │
│  │ Job Setup│  │ CV Upload    │  │ Results Dashboard     │    │
│  │ + JD     │  │ (Batch/Single│  │ (Ranking + Details)   │    │
│  └──────────┘  └──────────────┘  └───────────────────────┘    │
└────────────────────────────────────────────────────────────────┘
                              │ API calls
                              ▼
┌────────────────────────────────────────────────────────────────┐
│                      BACKEND (FastAPI)                           │
│  ┌──────────┐  ┌──────────────┐  ┌───────────────────────┐    │
│  │ /jobs    │  │ /upload      │  │ /candidates           │    │
│  │ CRUD     │  │ CV files     │  │ results + scores      │    │
│  └──────────┘  └──────────────┘  └───────────────────────┘    │
└────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌────────────────────────────────────────────────────────────────┐
│                     AI PIPELINE                                  │
│                                                                  │
│  ┌─────────┐   ┌───────────┐   ┌─────────┐   ┌───────────┐   │
│  │ PARSE   │──▶│ EXTRACT   │──▶│ MATCH   │──▶│ SCORE     │   │
│  │ CV→Text │   │ Text→JSON │   │ vs JD   │   │ & RANK    │   │
│  └─────────┘   └───────────┘   └─────────┘   └───────────┘   │
│       │              │               │              │           │
│       ▼              ▼               ▼              ▼           │
│  PyPDF2/docx    LLM (GPT-4o)   Embedding      Weighted        │
│  Tesseract      Structured      Cosine Sim     Multi-criteria  │
│                 Output                                          │
└────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌────────────────────────────────────────────────────────────────┐
│  STORAGE: SQLite (jobs, candidates, scores, extracted_data)     │
└────────────────────────────────────────────────────────────────┘
```

## AI Pipeline — Chi tiết từng bước

### Step 1: PARSE (CV → Raw Text)

```
Input: CV file (PDF / DOCX / Image)
Output: Raw text content

Logic:
  if file.type == PDF:
      text = PyPDF2.extract(file)
      if text is empty/garbage:  # scanned PDF
          text = Tesseract.OCR(file)
  elif file.type == DOCX:
      text = python-docx.extract(file)
  elif file.type == IMAGE:
      text = Tesseract.OCR(file)
```

### Step 2: EXTRACT (Raw Text → Structured JSON)

```
Input: Raw text
Output: Structured candidate profile (JSON)

Method: LLM with structured output

Prompt template:
  "Extract the following from this CV:
   - name, email, phone
   - education: [{degree, school, year, gpa}]
   - experience: [{title, company, duration_months, description}]
   - skills: [list]
   - certifications: [list]
   - total_years_experience: number
   - summary: 2-3 sentence summary"

Output schema (JSON):
{
  "name": "Nguyễn Văn A",
  "email": "a@email.com",
  "phone": "0901234567",
  "education": [
    {"degree": "Cử nhân CNTT", "school": "HCMUT", "year": 2020, "gpa": 3.5}
  ],
  "experience": [
    {"title": "Backend Developer", "company": "FPT", "duration_months": 24, "description": "..."}
  ],
  "skills": ["Python", "FastAPI", "PostgreSQL", "Docker"],
  "certifications": ["AWS SAA"],
  "total_years_experience": 4,
  "summary": "Backend developer 4 năm kinh nghiệm, chuyên Python/FastAPI..."
}
```

### Step 3: MATCH (Profile vs Job Description)

```
Input: Candidate profile JSON + Job Description
Output: Match analysis

Method: LLM scoring with criteria

Prompt template:
  "Given this job description: {jd}
   And this candidate profile: {profile}
   
   Score the candidate on each criterion (0-10):
   - skills_match: How well do their skills match required skills?
   - experience_match: Do they have relevant experience?
   - education_match: Does education meet requirements?
   - overall_fit: Overall suitability for the role
   
   For each score, provide a brief explanation."

Output:
{
  "skills_match": {"score": 8, "reason": "Has 4/5 required skills, missing Kubernetes"},
  "experience_match": {"score": 7, "reason": "4 years relevant, but no team lead exp"},
  "education_match": {"score": 9, "reason": "CS degree from top university"},
  "overall_fit": {"score": 8, "reason": "Strong technical match, growth potential"}
}
```

### Step 4: SCORE & RANK

```
Input: Match scores for all candidates
Output: Final ranking with weighted scores

Weights (configurable per job):
  - skills_match: 40%
  - experience_match: 30%
  - education_match: 15%
  - overall_fit: 15%

Final_score = Σ (score_i × weight_i) / 10 × 100

Ranking: Sort candidates by final_score DESC
```

## Data Models

```python
# Job
{
  "id": uuid,
  "title": "Backend Developer",
  "description": "Full JD text...",
  "requirements": {
    "required_skills": ["Python", "FastAPI"],
    "min_experience_years": 3,
    "education": "Bachelor CS or equivalent"
  },
  "weights": {"skills": 0.4, "experience": 0.3, "education": 0.15, "fit": 0.15},
  "created_at": datetime
}

# Candidate
{
  "id": uuid,
  "job_id": uuid,
  "file_name": "cv_nguyen_van_a.pdf",
  "raw_text": "...",
  "extracted_profile": {...},  # JSON from Step 2
  "match_result": {...},       # JSON from Step 3
  "final_score": 82.5,
  "status": "pending|shortlisted|rejected",
  "created_at": datetime
}
```

## API Endpoints

```
POST   /api/jobs              — Create job with JD
GET    /api/jobs              — List all jobs
GET    /api/jobs/{id}         — Get job detail

POST   /api/jobs/{id}/upload  — Upload CVs (multipart)
GET    /api/jobs/{id}/candidates — Get ranked candidates
GET    /api/candidates/{id}   — Get candidate detail + scores

POST   /api/jobs/{id}/scan    — Trigger AI scanning for uploaded CVs
```

## Tech Decisions

| Choice | Reason |
|--------|--------|
| Streamlit | Fastest UI prototyping, good enough for demo |
| FastAPI | Async, fast, auto-docs, Python ecosystem |
| SQLite | Zero config, single file, enough for prototype |
| GPT-4o-mini | Cheap ($0.15/1M input), fast, good at extraction |
| Single LLM call for extract+match | Simpler than embedding pipeline for prototype |

## Prototype Scope (MVP)

**In scope:**
- Upload PDF/DOCX CVs
- Extract info via LLM
- Score against JD
- Rank & display results
- Score breakdown per candidate

**Out of scope (future):**
- OCR for scanned/image CVs
- Batch processing queue
- User auth
- ATS integration
- Talent pool / candidate database across jobs
