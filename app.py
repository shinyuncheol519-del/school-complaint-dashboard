
from collections import Counter, defaultdict

import streamlit as st
from google.oauth2 import service_account
from googleapiclient.discovery import build

# ==========================================
# 기본 설정
# ==========================================
st.set_page_config(
    page_title="학교 민원 AI 분석 대시보드",
    page_icon="📊",
    layout="wide",
)

SPREADSHEET_ID = "1SqSUKqB9VzYElPvAdl3Hf_vAiygcMruboGyV6-Nzz_g"

# v3.3 재처리 결과 열 구조
# A 실행ID / B 분석시각 / C 모델 / D 프롬프트 버전
# E 민원ID / F 접수시간 / G 민원내용 / H 관련장소
# I 민원유형 / J 담당부서 / K 통합그룹ID / L 통합주제
# M 분류상태 / N 분석메모 / O 공개승인
RANGE_NAME = "AI_재처리결과!A1:O"

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets.readonly"
]


# ==========================================
# Google 서비스 계정 인증
# ==========================================
def get_sheets_service():
    service_account_info = dict(
        st.secrets["gcp_service_account"]
    )

    creds = service_account.Credentials.from_service_account_info(
        service_account_info,
        scopes=SCOPES,
    )

    return build(
        "sheets",
        "v4",
        credentials=creds,
        cache_discovery=False,
    )


# ==========================================
# 공개 승인된 최신 결과 불러오기
# ==========================================
@st.cache_data(ttl=30)
def load_public_data():

    service = get_sheets_service()

    result = (
        service.spreadsheets()
        .values()
        .get(
            spreadsheetId=SPREADSHEET_ID,
            range=RANGE_NAME,
        )
        .execute()
    )

    values = result.get("values", [])

    if len(values) <= 1:
        return [], False

    has_approval_column = len(values[0]) >= 15

    rows = []

    for raw_row in values[1:]:
        row = raw_row + [""] * (15 - len(raw_row))
        rows.append(row)

    run_ids = [
        str(row[0]).strip()
        for row in rows
        if str(row[0]).strip()
    ]

    if not run_ids:
        return [], has_approval_column

    # 가장 최근 실행 ID 선택
    latest_run_id = max(run_ids)

    records = []

    for row in rows:

        if str(row[0]).strip() != latest_run_id:
            continue

        # 공개 승인된 민원만 표시
        if str(row[14]).strip() != "승인":
            continue

        content = str(row[6]).strip()

        if not content:
            continue

        records.append({
            "content": content,
            "category": str(row[8]).strip(),
            "department": str(row[9]).strip(),
            "group_id": str(row[10]).strip(),
            "topic": str(row[11]).strip(),
            "ai_status": str(row[12]).strip(),
        })

    return records, has_approval_column


# ==========================================
# 보조 함수
# ==========================================
def split_departments(value):

    if not value:
        return ["미배정"]

    value = value.replace("，", ",").replace("\n", ",")

    departments = [
        item.strip()
        for item in value.split(",")
        if item.strip()
    ]

    return departments or ["미배정"]


def normalize_ai_status(value):

    value = str(value).strip().lower()

    if any(word in value for word in ["오류", "실패", "error"]):
        return "오류"

    if any(word in value for word in ["보류", "deferred", "대기"]):
        return "보류"

    if any(word in value for word in [
        "완료", "성공", "success", "classified"
    ]):
        return "완료"

    return "미분류"


# ==========================================
# 대시보드 제목
# ==========================================
st.title("📊 학교 민원 AI 분석 대시보드")

st.caption(
    "Google Forms → Google Sheets → AI 분석 → "
    "공개 승인 → 대시보드"
)

st.info(
    "발표 시연용 가상 민원 중 공개 검토와 승인을 마친 "
    "내용만 표시합니다. 실제 개인정보, 실명, 연락처, "
    "주소 또는 특정인을 비난하는 내용은 입력하지 마세요."
)

left, right = st.columns([5, 1])

with left:
    st.subheader("민원 분석 현황")

with right:
    if st.button("🔄 새로고침", use_container_width=True):
        st.cache_data.clear()
        st.rerun()


# ==========================================
# 데이터 불러오기
# ==========================================
try:

    records, has_approval_column = load_public_data()

except Exception:

    st.error(
        "데이터를 불러오지 못했습니다. "
        "Google Sheets 보기 권한과 "
        "Streamlit Secrets 설정을 확인해 주세요."
    )

    st.stop()


if not has_approval_column:

    st.warning(
        "공개 승인 열이 없습니다. "
        "AI_재처리결과 시트 O1에 '공개승인'을 입력해 주세요."
    )

    st.stop()


if not records:

    st.warning(
        "현재 공개 승인된 최신 실행 결과가 없습니다. "
        "검토를 마친 가상 민원에만 O열에 '승인'을 입력해 주세요."
    )

    st.stop()


# ==========================================
# 통계 계산
# ==========================================
total_count = len(records)

status_counts = Counter(
    normalize_ai_status(r["ai_status"])
    for r in records
)

department_counts = Counter()

for record in records:

    for department in split_departments(
        record["department"]
    ):
        department_counts[department] += 1


# ==========================================
# 핵심 지표
# ==========================================
st.markdown("### 핵심 분석 지표")

c1, c2, c3, c4 = st.columns(4)

c1.metric("공개 민원", f"{total_count}건")
c2.metric("AI 분석 완료", f"{status_counts['완료']}건")
c3.metric("분석 보류", f"{status_counts['보류']}건")
c4.metric("분석 오류", f"{status_counts['오류']}건")


# ==========================================
# 담당 부서별 분포
# ==========================================
st.divider()

st.markdown("### 담당 부서별 민원 분포")

for department, count in department_counts.most_common():

    st.write(f"**{department}** · {count}건")

    st.progress(
        count / max(department_counts.values(), default=1)
    )


# ==========================================
# AI 분석 상태
# ==========================================
st.divider()

st.markdown("### AI 분석 상태 분포")

status_labels = {
    "완료": "🟢",
    "보류": "🟡",
    "오류": "🔴",
    "미분류": "⚪",
}

for status in ["완료", "보류", "오류", "미분류"]:

    count = status_counts[status]

    st.write(
        f"{status_labels[status]} **{status}** · {count}건"
    )

    st.progress(
        count / total_count if total_count else 0
    )


# ==========================================
# 그룹별 유사 민원 분석
# ==========================================
st.divider()

st.header("🧩 유사 민원 그룹 분석")

grouped = defaultdict(list)

for record in records:

    group_id = record["group_id"]
    topic = record["topic"] or "주제 미지정"

    if group_id:
        grouped[(group_id, topic)].append(record)


if not grouped:

    st.info(
        "공개 승인된 민원 중 그룹 정보가 없습니다."
    )

else:

    group_counts = sorted(
        grouped.items(),
        key=lambda item: (
            -len(item[1]),
            item[0][0]
        )
    )

    g1, g2 = st.columns(2)

    g1.metric(
        "공개된 민원 그룹",
        f"{len(grouped)}개"
    )

    g2.metric(
        "그룹에 포함된 민원",
        f"{sum(len(items) for items in grouped.values())}건"
    )

    for (group_id, topic), items in group_counts:

        with st.expander(
            f"{topic} · {len(items)}건"
        ):

            st.caption(f"그룹 ID: {group_id}")

            for item in items:

                st.markdown("---")

                st.write(item["content"])

                st.caption(
                    f"유형: {item['category'] or '미지정'} · "
                    f"담당 부서: {item['department'] or '미배정'}"
                )


# ==========================================
# 민원 검색 및 필터
# ==========================================
st.divider()

st.header("🔎 가상 민원 검색")

st.caption(
    "공개 승인된 최신 실행 결과에서 민원 내용을 검색할 수 있습니다."
)

search_text = st.text_input(
    "민원 검색",
    placeholder="예: 세면대, 급식, 프로젝터...",
)

categories = sorted({
    r["category"]
    for r in records
    if r["category"]
})

category_options = ["전체"] + categories

selected_category = st.selectbox(
    "민원 유형 필터",
    category_options,
)

topics = sorted({
    r["topic"]
    for r in records
    if r["topic"]
})

topic_options = ["전체"] + topics

selected_topic = st.selectbox(
    "통합 주제 필터",
    topic_options,
)


filtered_records = []

query = search_text.strip().lower()

for record in records:

    if (
        selected_category != "전체"
        and record["category"] != selected_category
    ):
        continue

    if (
        selected_topic != "전체"
        and record["topic"] != selected_topic
    ):
        continue

    searchable_text = " ".join([
        record["content"],
        record["category"],
        record["department"],
        record["topic"],
        record["group_id"],
    ]).lower()

    if query and query not in searchable_text:
        continue

    filtered_records.append(record)


st.write(
    f"검색 결과: **{len(filtered_records)}건**"
)


# ==========================================
# 민원별 AI 분석 결과
# ==========================================
if not filtered_records:

    st.info(
        "검색 조건에 맞는 민원이 없습니다."
    )

else:

    for index, record in enumerate(
        filtered_records,
        start=1
    ):

        title_text = (
            f"{index}. "
            f"{record['category'] or '유형 미지정'}"
            f" · {record['department'] or '담당 부서 미지정'}"
        )

        with st.expander(title_text):

            st.markdown("**① 가상 민원 원문**")
            st.write(record["content"])

            col1, col2 = st.columns(2)

            with col1:
                st.markdown("**② 민원 유형**")
                st.write(
                    record["category"] or "미지정"
                )

            with col2:
                st.markdown("**③ 담당 부서**")
                st.write(
                    record["department"] or "미배정"
                )

            st.markdown("**④ 통합 주제**")
            st.write(
                record["topic"] or "주제 없음"
            )

            st.markdown("**⑤ AI 분석 상태**")

            status = normalize_ai_status(
                record["ai_status"]
            )

            if status == "완료":
                st.success("분석 완료")

            elif status == "보류":
                st.warning("분석 보류")

            elif status == "오류":
                st.error("분석 오류")

            else:
                st.info("미분류")


# ==========================================
# 하단 안내
# ==========================================
st.divider()

st.caption(
    "학교 민원 AI 자동화 시연 시스템 | "
    "최신 재처리 실행 결과 중 공개 승인된 가상 민원만 표시합니다. "
    "AI 분류는 시연용이며 최종 판단은 사람의 검토가 필요합니다."
)

