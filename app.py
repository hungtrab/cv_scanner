from concurrent.futures import ThreadPoolExecutor, as_completed
from io import BytesIO
from pathlib import Path

import streamlit as st

from scanner import process_cv

MAX_PARALLEL_CVS = 5


class _NamedBytesIO(BytesIO):
    """BytesIO subclass that accepts a .name attribute (PyPDF2/docx sniff filename)."""
from storage import (
    DEFAULT_CANDIDATE_STATUS,
    create_job_id,
    get_analysis_run,
    get_candidate_key,
    get_candidate_reviews,
    get_job,
    get_latest_analysis_run,
    init_db,
    list_analysis_runs,
    list_jobs,
    save_analysis_run,
    upsert_candidate_review,
    upsert_job,
)

SECTION_LABELS = {
    "skills_match": "Mức độ khớp kỹ năng",
    "experience_match": "Mức độ khớp kinh nghiệm",
    "education_match": "Mức độ khớp học vấn",
    "overall_fit": "Mức độ phù hợp tổng thể",
}

RECOMMENDATION_LABELS = {
    "shortlist": "NÊN VÀO VÒNG TIẾP THEO",
    "maybe": "CẦN XEM THÊM",
    "reject": "KHÔNG PHÙ HỢP",
}

CANDIDATE_STATUSES = {
    "new": "MỚI",
    "screening": "ĐANG SÀNG LỌC",
    "shortlist": "SHORTLIST",
    "interview": "PHỎNG VẤN",
    "offer": "OFFER",
    "rejected": "LOẠI",
}

JOB_FILES_PATTERN = "jd*.txt"
GRID_COLUMNS = 2


def render_text_with_translation(label: str, text: str, translation: str) -> None:
    if text:
        st.write(f"**{label}:** {text}")
    if translation:
        st.caption(f"Tạm dịch: {translation}")


def extract_inline_field(text: str, field_name: str) -> str:
    prefix = f"{field_name}:"
    for line in text.splitlines():
        if line.startswith(prefix):
            return line.split(":", 1)[1].strip()
    return ""


def extract_summary(text: str) -> str:
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line.startswith("Job Summary:"):
            summary = line.split(":", 1)[1].strip()
            if summary:
                return summary
            for next_line in lines[index + 1 :]:
                if next_line.strip():
                    return next_line.strip()
    for line in lines:
        stripped = line.strip()
        if stripped and ":" not in stripped:
            return stripped
    return "Chưa có tóm tắt JD."


def seed_jobs_from_files() -> None:
    existing_jobs = {job["source_file"] for job in list_jobs() if job.get("source_file")}
    base_dir = Path(__file__).resolve().parent
    for path in sorted(base_dir.glob(JOB_FILES_PATTERN)):
        if path.name in existing_jobs:
            continue
        content = path.read_text(encoding="utf-8")
        upsert_job(
            {
                "id": path.stem,
                "title": extract_inline_field(content, "Job Title") or path.stem,
                "company": extract_inline_field(content, "Company") or "Chưa rõ công ty",
                "location": extract_inline_field(content, "Location") or "Chưa rõ địa điểm",
                "summary": extract_summary(content),
                "description": content,
                "source_file": path.name,
            }
        )


def get_current_job_id() -> str:
    return st.query_params.get("job", "")


def open_job(job_id: str) -> None:
    st.query_params["job"] = job_id
    st.rerun()


def go_home() -> None:
    st.query_params.clear()
    st.rerun()


def create_manual_job(title: str, company: str, location: str, summary: str, description: str) -> str:
    job_id = create_job_id(title)
    upsert_job(
        {
            "id": job_id,
            "title": title.strip(),
            "company": company.strip() or "Chưa rõ công ty",
            "location": location.strip() or "Chưa rõ địa điểm",
            "summary": summary.strip() or extract_summary(description),
            "description": description.strip(),
            "source_file": "created-in-app",
        }
    )
    return job_id


def _snapshot_upload(file) -> _NamedBytesIO:
    """Read the upload into memory so it can be safely passed across threads."""
    buf = _NamedBytesIO(file.read())
    buf.name = file.name
    return buf


def run_analysis(job: dict, files: list) -> int:
    results = []
    errors = []
    total = len(files)
    progress = st.progress(0.0, text=f"Đang phân tích 0/{total} CV cho job {job['title']}...")

    snapshots = [_snapshot_upload(file) for file in files]
    workers = max(1, min(MAX_PARALLEL_CVS, total))

    completed = 0
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {
            executor.submit(process_cv, snap, job["description"]): snap.name
            for snap in snapshots
        }
        for future in as_completed(futures):
            file_name = futures[future]
            try:
                result = future.result()
            except Exception as exc:
                result = {"error": str(exc), "file_name": file_name}

            if "error" in result:
                errors.append(result)
            else:
                results.append(result)

            completed += 1
            progress.progress(
                completed / total,
                text=f"Đã phân tích {completed}/{total} CV cho job {job['title']}",
            )

    results.sort(key=lambda item: item["scores"].get("final_score", 0), reverse=True)
    return save_analysis_run(job["id"], results, errors)


def render_candidate_result(job_id: str, rank: int, result: dict, review: dict) -> None:
    scores = result["scores"]
    profile = result["profile"]
    final_score = scores.get("final_score", 0)
    recommendation = scores.get("recommendation", "")
    candidate_key = get_candidate_key(result)
    review_status = review.get("status", DEFAULT_CANDIDATE_STATUS)
    review_note = review.get("note", "")
    color = "🟢" if recommendation == "shortlist" else "🟡" if recommendation == "maybe" else "🔴"

    with st.expander(
        f"{color} #{rank} — {profile.get('name', result['file_name'])} — Score: {final_score}/100"
    ):
        for warning in result.get("warnings", []):
            st.warning(warning)

        status_col, updated_col = st.columns([2, 3])
        with status_col:
            st.write(f"**Trạng thái recruiter:** {CANDIDATE_STATUSES.get(review_status, review_status)}")
        with updated_col:
            if review.get("updated_at"):
                st.caption(f"Cập nhật review: {review['updated_at']}")

        with st.form(f"candidate_review_{job_id}_{candidate_key}"):
            status_value = st.selectbox(
                "Cập nhật trạng thái",
                options=list(CANDIDATE_STATUSES.keys()),
                index=list(CANDIDATE_STATUSES.keys()).index(review_status)
                if review_status in CANDIDATE_STATUSES
                else 0,
                format_func=lambda item: CANDIDATE_STATUSES[item],
            )
            note_value = st.text_area(
                "Ghi chú recruiter",
                value=review_note,
                height=90,
                placeholder="VD: Nên gọi vòng 1 vì có nền tảng ML tốt nhưng cần hỏi thêm về NLP.",
            )
            saved = st.form_submit_button("Lưu đánh giá recruiter")
            if saved:
                upsert_candidate_review(job_id, candidate_key, status_value, note_value)
                st.success("Đã lưu trạng thái ứng viên.")
                st.rerun()

        left_col, right_col = st.columns(2)
        with left_col:
            st.subheader("Hồ sơ ứng viên")
            st.write(f"**Email:** {profile.get('email', 'N/A')}")
            st.write(f"**Kinh nghiệm:** {profile.get('total_years_experience', '?')} năm")
            st.write(f"**Kỹ năng:** {', '.join(profile.get('skills', []))}")
            st.write(f"**Tóm tắt:** {profile.get('summary', '')}")
        with right_col:
            st.subheader("Chấm điểm chi tiết")
            for key in ["skills_match", "experience_match", "education_match", "overall_fit"]:
                item = scores.get(key, {})
                st.write(f"**{SECTION_LABELS[key]}:** {item.get('score', 0)}/10")
                render_text_with_translation(
                    "JD yêu cầu",
                    item.get("jd_requirements", ""),
                    item.get("jd_requirements_translation", ""),
                )
                render_text_with_translation(
                    "CV thể hiện",
                    item.get("cv_evidence", ""),
                    item.get("cv_evidence_translation", ""),
                )
                render_text_with_translation(
                    "Điểm chưa khớp",
                    item.get("gaps", ""),
                    item.get("gaps_translation", ""),
                )
                if item.get("reason"):
                    st.caption(item.get("reason"))
                st.divider()
            st.write(
                f"**Khuyến nghị AI:** {RECOMMENDATION_LABELS.get(recommendation, recommendation.upper())}"
            )
            st.write(f"**Đánh giá tổng quan:** {scores.get('summary', '')}")


def render_create_job_panel() -> None:
    with st.expander("Tạo job mới"):
        with st.form("create_job_form", clear_on_submit=True):
            title = st.text_input("Tên vị trí", placeholder="VD: AI Engineer")
            company = st.text_input("Công ty", placeholder="VD: FPT Smart Cloud")
            location = st.text_input("Địa điểm", placeholder="VD: Ha Noi / Hybrid")
            summary = st.text_area("Tóm tắt ngắn", height=100, placeholder="1-3 câu mô tả nhanh về job")
            description = st.text_area(
                "JD đầy đủ",
                height=260,
                placeholder="Paste toàn bộ JD tại đây. Có thể dùng tiếng Việt hoặc tiếng Anh.",
            )
            submitted = st.form_submit_button("Tạo job", type="primary")

        if submitted:
            if not title.strip() or not description.strip():
                st.error("Cần nhập ít nhất tên vị trí và JD đầy đủ.")
            else:
                job_id = create_manual_job(title, company, location, summary, description)
                st.success("Đã tạo job mới.")
                open_job(job_id)


def render_job_grid(jobs: list[dict]) -> None:
    st.header("Danh sách công việc")
    st.caption(
        "Mỗi ô là một job riêng. Upload CV trực tiếp trong ô đó, bấm phân tích, sau đó mở trang chi tiết để xem ranking."
    )
    render_create_job_panel()

    columns = st.columns(GRID_COLUMNS)
    for index, job in enumerate(jobs):
        latest_run = get_latest_analysis_run(job["id"])
        result_count = len(latest_run.get("results", []))
        error_count = len(latest_run.get("errors", []))
        run_count = len(list_analysis_runs(job["id"]))

        with columns[index % GRID_COLUMNS]:
            with st.container(border=True):
                st.subheader(job["title"])
                st.caption(f"{job['company']} • {job['location']}")
                st.write(job["summary"])
                st.caption(f"Nguồn JD: {job['source_file']}")

                if result_count:
                    st.success(f"Run mới nhất có {result_count} ứng viên hợp lệ")
                else:
                    st.info("Chưa có kết quả phân tích")

                if error_count:
                    st.warning(f"Run mới nhất có {error_count} CV lỗi")

                if latest_run.get("created_at"):
                    st.caption(f"Lần phân tích gần nhất: {latest_run['created_at']} • Tổng số run: {run_count}")

                with st.expander("Mở rộng ô công việc"):
                    uploaded_files = st.file_uploader(
                        "Upload CV ứng viên",
                        type=["pdf", "docx"],
                        accept_multiple_files=True,
                        key=f"upload_{job['id']}",
                    )
                    action_left, action_right = st.columns(2)
                    with action_left:
                        if st.button("Phân tích", key=f"analyze_{job['id']}", disabled=not uploaded_files):
                            run_analysis(job, uploaded_files)
                            st.rerun()
                    with action_right:
                        if st.button("Mở trang job", key=f"open_{job['id']}"):
                            open_job(job["id"])


def render_analysis_run_selector(job: dict) -> dict:
    runs = list_analysis_runs(job["id"])
    if not runs:
        return {"id": None, "job_id": job["id"], "results": [], "errors": [], "created_at": ""}

    options = {f"Run #{run['id']} • {run['created_at']}": run["id"] for run in runs}
    selected_label = st.selectbox("Chọn lần phân tích", options=list(options.keys()))
    selected_run = get_analysis_run(options[selected_label])
    return selected_run or runs[0]


def render_status_metrics(results: list[dict], reviews: dict[str, dict]) -> None:
    counts = {status: 0 for status in CANDIDATE_STATUSES}
    for result in results:
        candidate_key = get_candidate_key(result)
        status = reviews.get(candidate_key, {}).get("status", DEFAULT_CANDIDATE_STATUS)
        counts[status] = counts.get(status, 0) + 1

    metric_cols = st.columns(4)
    items = [
        ("MỚI", counts["new"]),
        ("SÀNG LỌC", counts["screening"]),
        ("SHORTLIST", counts["shortlist"]),
        ("PHỎNG VẤN+", counts["interview"] + counts["offer"]),
    ]
    for column, (label, value) in zip(metric_cols, items):
        column.metric(label, value)


def render_job_detail(job: dict) -> None:
    top_left, top_right = st.columns([1, 4])
    with top_left:
        if st.button("← Về dashboard"):
            go_home()
    with top_right:
        st.title(job["title"])
        st.caption(f"{job['company']} • {job['location']} • {job['source_file']}")

    st.write(job["summary"])

    with st.expander("Xem toàn bộ JD"):
        st.text(job["description"])

    with st.expander("Upload thêm CV cho job này"):
        uploaded_files = st.file_uploader(
            "Upload CV ứng viên cho job này",
            type=["pdf", "docx"],
            accept_multiple_files=True,
            key=f"detail_upload_{job['id']}",
        )
        if st.button("Phân tích CV cho job này", disabled=not uploaded_files, key=f"detail_analyze_{job['id']}"):
            new_run_id = run_analysis(job, uploaded_files)
            st.success(f"Đã tạo run phân tích mới #{new_run_id}.")
            st.rerun()

    st.header("Bảng xếp hạng ứng viên")
    selected_run = render_analysis_run_selector(job)
    results = selected_run.get("results", [])
    errors = selected_run.get("errors", [])
    reviews = get_candidate_reviews(job["id"])

    if not results and not errors:
        st.info("Job này chưa có kết quả. Quay lại dashboard hoặc upload CV ngay tại trang này để bắt đầu.")
        return

    metric_left, metric_mid, metric_right = st.columns(3)
    metric_left.metric("Số CV hợp lệ", len(results))
    metric_mid.metric("Số CV lỗi", len(errors))
    metric_right.metric("Tổng hồ sơ", len(results) + len(errors))

    if selected_run.get("created_at"):
        st.caption(f"Đang xem run được tạo lúc: {selected_run['created_at']}")

    render_status_metrics(results, reviews)

    if errors:
        with st.expander("Xem các CV lỗi"):
            for error in errors:
                st.write(f"**{error.get('file_name', 'Unknown file')}:** {error.get('error', 'Unknown error')}")

    for rank, result in enumerate(results, 1):
        candidate_key = get_candidate_key(result)
        render_candidate_result(job["id"], rank, result, reviews.get(candidate_key, {}))


st.set_page_config(page_title="AI CV Workflow", page_icon="📄", layout="wide")
init_db()
seed_jobs_from_files()

jobs = list_jobs()
current_job_id = get_current_job_id()

st.title("📄 AI CV Workflow")
st.caption(
    "Quản lý nhiều job, lưu lịch sử phân tích, upload CV theo từng job, và theo dõi trạng thái recruiter cho từng ứng viên."
)

if not jobs:
    st.warning("Chưa có job nào. Hãy tạo job mới trên giao diện hoặc thêm file jd*.txt vào thư mục project.")
elif current_job_id:
    selected_job = get_job(current_job_id)
    if not selected_job:
        st.error("Không tìm thấy job được yêu cầu.")
        if st.button("Quay về dashboard"):
            go_home()
    else:
        render_job_detail(selected_job)
else:
    render_job_grid(jobs)
