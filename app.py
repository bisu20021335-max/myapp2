import streamlit as st
import pandas as pd
import requests
import plotly.express as px
from datetime import datetime
import uuid

# 1. 페이지 기본 설정
st.set_page_config(page_title="팀 예산 관리 대시보드", page_icon="📊", layout="wide")

# 2. Apps Script URL 가져오기 (Secrets 사용)
try:
    APPS_SCRIPT_URL = st.secrets["APPS_SCRIPT_URL"]
except KeyError:
    st.error("⚠️ Streamlit Secrets에 `APPS_SCRIPT_URL`이 설정되지 않았습니다.")
    st.info("로컬 테스트 중이라면 `.streamlit/secrets.toml` 파일을 생성하여 URL을 입력하세요.")
    st.stop()

# 3. 데이터 로드 및 저장 함수
@st.cache_data(ttl=5) # 5초 동안 캐시 유지 (데이터를 자주 갱신하기 위함)
def load_data():
    try:
        response = requests.get(APPS_SCRIPT_URL)
        if response.status_code == 200:
            data = response.json()
            if not data:
                return pd.DataFrame(columns=["ID", "Timestamp", "Member", "Month", "Category", "Amount"])
            
            df = pd.DataFrame(data)
            # 금액(Amount)을 숫자형으로 변환
            df['Amount'] = pd.to_numeric(df['Amount'], errors='coerce').fillna(0)
            return df
        else:
            st.error("데이터를 불러오는데 실패했습니다.")
            return pd.DataFrame()
    except Exception as e:
        st.error(f"데이터 연결 오류: {e}")
        return pd.DataFrame()

def save_data(entry):
    try:
        response = requests.post(APPS_SCRIPT_URL, json=entry)
        # 구글 앱스스크립트는 경우에 따라 200 또는 302를 반환할 수 있음
        if response.status_code in [200, 302]: 
            return True
        return False
    except Exception as e:
        st.error(f"저장 중 오류 발생: {e}")
        return False

# 4. 화면 구성
st.title("📊 팀 예산 관리 시스템")
st.caption("부장님 보고용 월별 예산 취합 및 대시보드 (DB: Google Sheets)")

tab1, tab2 = st.tabs(["📝 데이터 입력", "📈 전체 대시보드"])

# --- 탭 1: 데이터 입력 ---
with tab1:
    col1, col2 = st.columns([1, 2])
    
    with col1:
        st.subheader("내역 입력")
        with st.form("budget_form"):
            member = st.selectbox("팀원 선택", ["부장님", "팀원1", "팀원2", "팀원3", "팀원4"])
            
            # Streamlit은 month_picker가 없어 date_input으로 대체 후 연-월 추출
            selected_date = st.date_input("해당 월 (날짜가 속한 '월'로 기록됩니다)", value=datetime.today())
            month_str = f"{selected_date.year}-{selected_date.month:02d}"
            
            category = st.selectbox("예산 항목", ["수선유지비", "비품", "개량공사"])
            amount = st.number_input("사용 금액 (원)", min_value=0, step=1000)
            
            submitted = st.form_submit_button("기록 저장하기", use_container_width=True)
            
            if submitted:
                if amount <= 0:
                    st.warning("금액은 0원보다 커야 합니다.")
                else:
                    new_entry = {
                        "id": str(uuid.uuid4()),
                        "member": member,
                        "month": month_str,
                        "category": category,
                        "amount": amount
                    }
                    with st.spinner("구글 시트에 데이터를 저장하는 중..."):
                        success = save_data(new_entry)
                        
                    if success:
                        st.success("예산 데이터가 성공적으로 기록되었습니다.")
                        load_data.clear() # 새 데이터를 위해 캐시 초기화
                        st.rerun() # 화면 새로고침
                    else:
                        st.error("데이터 저장에 실패했습니다. 관리자에게 문의하세요.")
                        
    with col2:
        st.subheader("📂 최근 입력 내역")
        df = load_data()
        
        if not df.empty:
            # Timestamp를 기준으로 최신순 정렬
            display_df = df.sort_values(by="Timestamp", ascending=False).drop(columns=["ID"])
            # 금액 포맷팅
            display_df['Amount'] = display_df['Amount'].apply(lambda x: f"{int(x):,} 원")
            st.dataframe(display_df, use_container_width=True, hide_index=True)
        else:
            st.info("아직 등록된 데이터가 없습니다.")

# --- 탭 2: 전체 대시보드 ---
with tab2:
    df = load_data()
    
    if df.empty:
        st.warning("분석할 예산 데이터가 없습니다. 먼저 데이터를 입력해주세요.")
    else:
        # 요약 통계 계산
        total_amount = df['Amount'].sum()
        cat_sum = df.groupby('Category')['Amount'].sum()
        top_cat = cat_sum.idxmax() if not cat_sum.empty else "-"
        top_cat_amount = cat_sum.max() if not cat_sum.empty else 0
        
        # 핵심 지표 표시
        m1, m2, m3 = st.columns(3)
        m1.metric("💰 전체 누적 사용액", f"{int(total_amount):,} 원")
        m2.metric("👑 이번 달 최대 사용 항목", f"{top_cat}", f"{int(top_cat_amount):,} 원")
        m3.metric("📝 총 데이터 건수", f"{len(df)} 건")
        
        st.divider()
        
        # 차트 영역
        chart_col1, chart_col2 = st.columns(2)
        
        with chart_col1:
            st.markdown("##### 🏠 항목별 예산 분포")
            fig_cat = px.pie(
                cat_sum.reset_index(), 
                values='Amount', 
                names='Category', 
                hole=0.4,
                color_discrete_sequence=px.colors.qualitative.Pastel
            )
            st.plotly_chart(fig_cat, use_container_width=True)
            
        with chart_col2:
            st.markdown("##### 👥 팀원별 누적 사용액")
            mem_sum = df.groupby('Member')['Amount'].sum().reset_index()
            fig_mem = px.bar(
                mem_sum, 
                x='Member', 
                y='Amount', 
                text_auto='.2s',
                color_discrete_sequence=['#60a5fa']
            )
            fig_mem.update_layout(xaxis_title="팀원", yaxis_title="사용액 (원)")
            st.plotly_chart(fig_mem, use_container_width=True)
            
        st.divider()
        st.markdown("##### 📅 월별/항목별 요약 테이블 (취합본)")
        
        # 피벗 테이블 생성
        pivot_df = df.pivot_table(index='Month', columns='Category', values='Amount', aggfunc='sum', fill_value=0)
        
        # 필수 열(항목) 확인 및 추가
        for cat in ["수선유지비", "비품", "개량공사"]:
            if cat not in pivot_df.columns:
                pivot_df[cat] = 0
                
        # 합계 계산
        pivot_df['합계'] = pivot_df.sum(axis=1)
        
        # 컬럼 순서 정렬
        cols = ["수선유지비", "비품", "개량공사", "합계"]
        pivot_df = pivot_df[[c for c in cols if c in pivot_df.columns]]
        
        # 통화 포맷팅
        for col in pivot_df.columns:
            pivot_df[col] = pivot_df[col].apply(lambda x: f"{int(x):,}")
            
        # 최신 월이 맨 위로 오도록 정렬
        pivot_df = pivot_df.sort_index(ascending=False)
        st.dataframe(pivot_df, use_container_width=True)
