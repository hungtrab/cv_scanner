# AI CV Scanner — Pitch Deck Outline

## Slide 1 — Problem

**Tuyển dụng đang tốn quá nhiều thời gian và thiếu nhất quán**

- HR trung bình mất 7.4 giây scan 1 CV (nghiên cứu Ladders, 2018) → dễ bỏ sót
- Doanh nghiệp vừa nhận 100-500 CV/đợt tuyển → 1 HR xử lý mất 2-3 ngày
- Đánh giá chủ quan, không nhất quán giữa các HR
- Bias vô thức (trường đại học, giới tính, tuổi)
- CV format đa dạng (PDF, Word, ảnh scan) → khó so sánh

---

## Slide 2 — Current Workflow Pain

**Quy trình hiện tại:**

```
Đăng tin → Nhận CV (email/form) → HR đọc từng CV → Ghi chú Excel 
→ So sánh thủ công → Chọn shortlist → Phỏng vấn
```

**Pain points cụ thể:**
- ⏱️ Thời gian: 2-3 ngày screening cho 1 vị trí
- 🎯 Accuracy: Miss ứng viên tốt vì mệt/bias
- 📊 Không có data: Không track được lý do loại/chọn
- 🔄 Lặp lại: Mỗi đợt tuyển làm lại từ đầu
- 💰 Chi phí: Cost-per-hire cao vì quy trình dài

---

## Slide 3 — AI Solution

**AI CV Scanner — Tự động phân tích, scoring & ranking ứng viên**

Core value proposition:
> "Từ 2 ngày screening xuống 2 phút, với độ chính xác và nhất quán cao hơn"

**3 tầng AI:**
1. **Extract** — OCR + NLP trích xuất thông tin từ CV (tên, kinh nghiệm, skills, học vấn)
2. **Match** — So sánh profile ứng viên với Job Description (JD)
3. **Score & Rank** — Chấm điểm đa tiêu chí, xếp hạng ứng viên

**Điểm khác biệt:**
- Không thay thế HR, mà hỗ trợ ra quyết định nhanh hơn
- Giải thích được lý do scoring (explainable AI)
- Customizable criteria theo từng vị trí

---

## Slide 4 — User Flow

```
HR tạo Job → Paste/upload JD → Set tiêu chí (skills, YoE, education...)
    ↓
Upload CVs (batch) → AI tự động parse & extract
    ↓
Dashboard: Ranked list + Score breakdown
    ↓
HR review top candidates → Approve/Reject với notes
    ↓
Export shortlist → Chuyển sang phỏng vấn
```

**Key interactions:**
- Drag & drop upload (hỗ trợ PDF, DOCX, ảnh)
- Real-time processing với progress bar
- Click vào candidate → xem chi tiết matching
- Filter/sort theo criteria

---

## Slide 5 — Prototype/UI

**Demo screens:**
1. Dashboard — Overview các job đang tuyển
2. Job Detail — Upload CV + xem ranked candidates
3. Candidate Detail — Score breakdown, extracted info, highlight match/mismatch
4. Comparison View — So sánh 2-3 ứng viên side-by-side

*(Kèm screenshot prototype thực tế)*

---

## Slide 6 — Demo

**Live demo flow:**
1. Tạo job "Backend Developer" với JD thật
2. Upload 3-5 CV mẫu (đa dạng format)
3. Xem AI xử lý real-time
4. Show kết quả: ranking, score breakdown
5. Drill down 1 candidate → giải thích scoring

**Highlight:**
- Tốc độ xử lý (< 10s/CV)
- Accuracy của extraction
- Explainability của scoring

---

## Slide 7 — Architecture

```
┌─────────────┐     ┌──────────────┐     ┌─────────────────┐
│   Frontend  │────▶│   Backend    │────▶│   AI Pipeline   │
│  (Streamlit)│◀────│  (FastAPI)   │◀────│                 │
└─────────────┘     └──────────────┘     └─────────────────┘
                           │                       │
                           ▼                       ▼
                    ┌──────────────┐     ┌─────────────────┐
                    │   Database   │     │   LLM Service   │
                    │  (SQLite)    │     │ (OpenAI/Claude) │
                    └──────────────┘     └─────────────────┘
```

**AI Pipeline chi tiết:**
```
CV (PDF/DOCX/IMG)
    ↓
[1] Document Parser (PyPDF2 / python-docx / Tesseract OCR)
    ↓
[2] Info Extraction (LLM: structured output → JSON)
    ↓
[3] JD Matching (Embedding similarity + criteria scoring)
    ↓
[4] Final Score (weighted multi-criteria)
    ↓
Ranked Results + Explanation
```

**Tech stack:**
- Frontend: Streamlit (rapid prototyping)
- Backend: Python/FastAPI
- AI: OpenAI GPT-4o / Claude (extraction + scoring)
- Embedding: text-embedding-3-small (semantic matching)
- Storage: SQLite (prototype) → PostgreSQL (production)

---

## Slide 8 — Feasibility

**Tại sao solution này khả thi:**

| Yếu tố | Đánh giá |
|---------|----------|
| Tech maturity | LLM extraction đã rất tốt với structured data |
| Cost | ~$0.01-0.05/CV (GPT-4o-mini) → scalable |
| Accuracy | LLM extract info từ CV đạt 90%+ |
| Time to market | MVP 2-4 tuần, production 2-3 tháng |
| Market | VN có 500K+ doanh nghiệp tuyển dụng hàng năm |

**Risks & Mitigation:**
- Data privacy → On-premise option, không lưu CV sau xử lý
- LLM hallucination → Validation layer + human review
- Bias → Blind mode (ẩn tên, ảnh, giới tính)

---

## Slide 9 — Progress

**Đã hoàn thành:**
- ✅ Research & problem validation
- ✅ Architecture design
- ✅ Working prototype (upload → extract → score → rank)
- ✅ Demo với 3 job positions thực tế
- ✅ Test với 20+ CV thật

**Kết quả test:**
- Extraction accuracy: ~92%
- Processing time: 5-8s/CV
- HR feedback: "Tiết kiệm 70% thời gian screening"

---

## Slide 10 — Roadmap & Impact

**Roadmap:**
| Phase | Timeline | Deliverable |
|-------|----------|-------------|
| MVP | Tháng 1-2 | Core scanning + basic dashboard |
| V1.0 | Tháng 3-4 | Multi-job, team collab, analytics |
| V2.0 | Tháng 5-6 | ATS integration, talent pool, AI interview prep |

**Impact dự kiến:**
- ⏱️ Giảm 80% thời gian screening
- 🎯 Tăng 30% quality of hire (không miss good candidates)
- 💰 Giảm cost-per-hire 50%
- 📊 Data-driven hiring decisions

**Business model:**
- SaaS subscription: 500K-2M VNĐ/tháng theo số job/CV
- Target: SME 50-500 nhân viên, tuyển 5-20 vị trí/năm
