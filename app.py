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

# v4.0 결과 시트 구조
# A 실행ID / B 분석시각 / C 모델 / D 프롬프트버전
# E 민원ID / F 접수시간 / G 민원내용 / H 관련장소
# I 민원유형 / J 담당부서 / K 통합그룹ID / L 통합주제
# M 분류상태 / N 분석메모 / O 적절성판정
# P 감지유형 / Q 판단근거

RANGE_NAME = "AI_v4_결과!A1:Q"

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
# v4 결과 불러오기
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
        return []

    records = []

    for raw_row in values[1:]:

        row = raw_row + [""] * (17 - len(raw_row))

        content = str(row[6]).strip()

        if not content:
            continue

        records.append({
            "run_id": str(row[0]).strip(),
            "analyzed_at": str(row[1]).strip(),
            "model": str(row[2]).strip(),
            "prompt_version": str(row[3]).strip(),
            "complaint_id": str(row[4]).strip(),
            "received_at": str(row[5]).strip(),
            "content": content,
            "location": str(row[7]).strip(),
            "category": str(row[8]).strip(),
            "department": str(row[9]).strip(),
            "group_id": str(row[10]).strip(),
            "topic": str(row[11]).strip(),
            "ai_status": str(row[12]).strip(),
            "analysis_note": str(row[13]).strip(),
            "suitability": str(row[14]).strip(),
            "detection_type": str(row[15]).strip(),
            "reason": str(row[16]).strip(),
        })

    # 민원ID 기준 중복 제거
    unique_records = {}

    for record in records:
        complaint_id = record["complaint_id"]

        if complaint_id:
            unique_records[complaint_id] = record

    return list(unique_records.values())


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
# 제목
# ==========================================
st.title("📊 학교 민원 AI 분석 대시보드")

st.caption(
    "Google Forms → Google Sheets → AI 분석 → Streamlit"
)

st.info(
    "발표 시연용 가상 민원 데이터입니다. "
    "실제 개인정보나 특정인을 식별할 수 있는 정보는 "
    "공개하지 않습니다."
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

    records = load_public_data()

except Exception as e:

    st.error("Google Sheets 데이터를 불러오지 못했습니다.")

    st.code(str(e))

    st.stop()


if not records:

    st.warning(
        "AI_v4_결과 시트에 표시할 민원이 없습니다."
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

suitability_counts = Counter(
    r["suitability"] or "판단보류"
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

c1.metric("전체 민원", f"{total_count}건")
c2.metric("AI 분석 완료", f"{status_counts['완료']}건")
c3.metric("분석 보류", f"{status_counts['보류']}건")
c4.metric("분석 오류", f"{status_counts['오류']}건")


# ==========================================
# 적절성 판정
# ==========================================
st.divider()

st.markdown("### 민원 적절성 판정")

s1, s2, s3 = st.columns(3)

s1.metric(
    "적절",
    f"{suitability_counts['적절']}건"
)

s2.metric(
    "부적절",
    f"{suitability_counts['부적절']}건"
)

s3.metric(
    "판단 보류",
    f"{suitability_counts['판단보류']}건"
)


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

    st.info("민원 그룹 정보가 없습니다.")

else:

    group_counts = sorted(
        grouped.items(),
        key=lambda item: (
            -len(item[1]),
            item[0][0]
        )
    )

    g1, g2 = st.columns(2)

    g1.metric("민원 그룹", f"{len(grouped)}개")

    g2.metric(
        "그룹에 포함된 민원",
        f"{sum(len(items) for items in grouped.values())}건"
    )

    for (group_id, topic), items in group_counts:

        with st.expander(f"{topic} · {len(items)}건"):

            st.caption(f"그룹 ID: {group_id}")

            for item in items:

                st.markdown("---")

                st.write(item["content"])

                st.caption(
                    f"민원 ID: {item['complaint_id']} · "
                    f"유형: {item['category'] or '미지정'} · "
                    f"담당 부서: {item['department'] or '미배정'}"
                )


# ==========================================
# 민원 검색 및 필터
# ==========================================
st.divider()

st.header("🔎 가상 민원 검색")

search_text = st.text_input(
    "민원 검색",
    placeholder="예: 세면대, 급식, 프로젝터..."
)

categories = sorted({
    r["category"]
    for r in records
    if r["category"]
})

category_options = ["전체"] + categories

selected_category = st.selectbox(
    "민원 유형 필터",
    category_options
)

topics = sorted({
    r["topic"]
    for r in records
    if r["topic"]
})

topic_options = ["전체"] + topics

selected_topic = st.selectbox(
    "통합 주제 필터",
    topic_options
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
        record["complaint_id"],
        record["content"],
        record["category"],
        record["department"],
        record["topic"],
        record["group_id"],
        record["suitability"],
        record["detection_type"],
    ]).lower()

    if query and query not in searchable_text:
        continue

    filtered_records.append(record)


st.write(f"검색 결과: **{len(filtered_records)}건**")


# ==========================================
# 민원별 AI 분석 결과
# ==========================================
if not filtered_records:

    st.info("검색 조건에 맞는 민원이 없습니다.")

else:

    for index, record in enumerate(filtered_records, start=1):

        title_text = (
            f"{index}. {record['complaint_id']} · "
            f"{record['category'] or '유형 미지정'} · "
            f"{record['department'] or '담당 부서 미지정'}"
        )

        with st.expander(title_text):

            st.markdown("**① 가상 민원 원문**")
            st.write(record["content"])

            col1, col2 = st.columns(2)

            with col1:
                st.markdown("**② 민원 유형**")
                st.write(record["category"] or "미지정")

            with col2:
                st.markdown("**③ 담당 부서**")
                st.write(record["department"] or "미배정")

            st.markdown("**④ 관련 장소**")
            st.write(record["location"] or "미지정")

            st.markdown("**⑤ 통합 주제**")
            st.write(record["topic"] or "주제 없음")

            st.markdown("**⑥ AI 분석 상태**")

            status = normalize_ai_status(record["ai_status"])

            if status == "완료":
                st.success("분석 완료")
            elif status == "보류":
                st.warning("분석 보류")
            elif status == "오류":
                st.error("분석 오류")
            else:
                st.info("미분류")

            st.markdown("**⑦ 적절성 판정**")

            suitability = record["suitability"] or "판단보류"

            if suitability == "적절":
                st.success(suitability)
            elif suitability == "부적절":
                st.warning(suitability)
            else:
                st.info(suitability)

            st.markdown("**⑧ 감지 유형**")
            st.write(record["detection_type"] or "해당 없음")

            st.markdown("**⑨ AI 판단 근거**")
            st.write(record["reason"] or "판단 근거 없음")

            st.markdown("**⑩ AI 분석 메모**")
            st.write(record["analysis_note"] or "메모 없음")

            st.caption(
                f"민원 ID: {record['complaint_id']} · "
                f"분석 모델: {record['model']} · "
                f"프롬프트: {record['prompt_version']}"
            )


# ==========================================
# 하단 안내
# ==========================================
st.divider()

st.caption(
    "학교 민원 AI 자동화 시연 시스템 | "
    "AI 분석은 시연용이며 최종 판단은 사람의 검토가 필요합니다."
)
