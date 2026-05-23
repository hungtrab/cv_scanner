# AI CV Scanner — Prototype

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
# Edit .env → add your DeepSeek API key
```

Default config now supports DeepSeek directly:

```env
DEEPSEEK_API_KEY=your_key
LLM_MODEL=deepseek-v4-flash
LLM_BASE_URL=https://api.deepseek.com
```

If you want to use OpenAI instead, set `OPENAI_API_KEY` and optionally change `LLM_MODEL`.

## Run

```bash
streamlit run app.py
```

Open http://localhost:8501 → Paste JD → Upload CVs → Click Scan & Rank.
