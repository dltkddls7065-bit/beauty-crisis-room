"""BEAUTY CRISIS ROOM — an evidence-aware cosmetic reporting signal workbench.

Run with: streamlit run app.py
This is NOT a medical diagnostic tool, product-safety verdict, or risk estimator.
All descriptive figures derive from the supplied openFDA snapshot.
"""
from __future__ import annotations
import hmac
import json
import os
from pathlib import Path
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from analytics import (
    BASE, CATEGORIES, TRAIN_TO, LAST_COMPLETE_MONTH, data_audit,
    detect_signals, filter_cases, load_cases, monthly_counts,
    stress_test, triage_queue
)

# ───────────────────── Global application configuration ─────────────────────
st.set_page_config(page_title='BEAUTY CRISIS ROOM | Signal Intelligence',
                   page_icon='🟣',layout='wide',initial_sidebar_state='expanded')
PINK='#EA6C90'; TEAL='#44C7BD'; BLUE='#6C87F4'; INK='#17243B'; GREY='#6C7588'
PALETTE=[PINK,BLUE,TEAL,'#8D72D8','#F4AC61','#7FC39C','#B28ACF','#BAC3D6']

st.markdown('''<style>
:root {--brand:#EA6C90;}
html,body,[class*="css"]{font-family:"Pretendard","Noto Sans KR",sans-serif;}
[data-testid="stAppViewContainer"] {background:#f7f8fc;}
section[data-testid="stSidebar"] {background:#fff; border-right:1px solid #e9edf5;}
.block-container{padding-top:1.6rem; padding-bottom:4rem;max-width:1450px;}
h1,h2,h3{color:#17243B;letter-spacing:-.025em;}
.hero{background:linear-gradient(120deg,#25254D,#3C315B 60%,#8F5685);border-radius:22px;
 padding:32px 34px;color:#fff;margin-bottom:20px;box-shadow:0 12px 26px #20233a18;}
.hero h1{color:#fff;font-weight:820;margin:4px 0 10px;font-size:34px;}
.hero p{color:#eaeaf8;font-size:14px;max-width:900px;line-height:1.8;margin:0;}
.eyebrow{font-size:12px;letter-spacing:.19em;font-weight:760;color:#ffd6e1;}
.info-panel{padding:17px 22px;border-radius:14px;border:1px solid #e3e7f3;background:white;
 color:#33435c;line-height:1.7;margin-top:6px;margin-bottom:14px;}
.labeltag{display:inline-block;background:#e9faf7;color:#247a72;padding:3px 10px;
 border-radius:14px;font-size:11px;font-weight:650;margin-right:6px;}
.warningtag{display:inline-block;background:#fff1ed;color:#a55143;padding:3px 10px;
 border-radius:14px;font-size:11px;font-weight:650;}
[data-testid="stMetric"]{background:#fff;border:1px solid #e8ebf4;border-radius:16px;
 padding:17px 20px;box-shadow:0 5px 15px #15243a08;}
[data-testid="stMetricLabel"]{color:#67738d;}
[data-testid="stMetricValue"]{color:#202e4b;}
div.stButton>button[kind="primary"]{background:#6542b0;border-color:#6542b0;border-radius:10px;}
[data-testid="stDataFrame"]{border:1px solid #e8ebf2;border-radius:10px;}
hr{border-top:1px solid #e8ebf2;}
</style>''',unsafe_allow_html=True)


def secret_password()->str|None:
    # Never commit the actual password to a public repository.
    try:
        secret=st.secrets.get('APP_PASSWORD')
        if secret:return str(secret)
    except Exception:
        pass
    return os.getenv('APP_PASSWORD')


def auth_gate():
    expected=secret_password()
    if not expected:
        st.error('접속 비밀번호가 설정되지 않았습니다. 운영자는 Streamlit Secrets에 APP_PASSWORD를 입력해 주세요.')
        st.stop()
    if not st.session_state.get('authenticated',False):
        st.markdown('''<div class="hero"><div class="eyebrow">SIGNAL INTELLIGENCE WORKBENCH</div>
          <h1>BEAUTY CRISIS ROOM</h1><p>화장품 이상반응 신고 데이터에서 비정상적인 신고 패턴을 발견하고,
          담당자가 먼저 검토할 기록을 찾는 AI 비즈니스 의사결정 지원 도구입니다.</p></div>''',unsafe_allow_html=True)
        c,_=st.columns([1,1.6])
        with c:
            with st.form('login_form',clear_on_submit=False):
                st.subheader('팀 워크스페이스 접속')
                guess=st.text_input('접속 비밀번호',type='password',placeholder='과제에서 지정된 비밀번호')
                ok=st.form_submit_button('접속하기',type='primary',use_container_width=True)
            if ok:
                if hmac.compare_digest(guess,expected):
                    st.session_state['authenticated']=True
                    st.rerun()
                else:st.error('비밀번호가 일치하지 않습니다.')
        st.caption('이 시스템은 의료적 위험도나 인과관계를 판단하지 않습니다. 공개 신고 기록의 검토 우선순위만 제시합니다.')
        st.stop()


def section_head(title:str, desc:str=''):
    st.markdown(f'### {title}')
    if desc:st.caption(desc)


def report_chart(fig,title:str|None=None,height=350):
    fig.update_layout(template='plotly_white',height=height,
                      margin=dict(t=35 if title else 15,b=15,l=10,r=10),
                      font=dict(family='Noto Sans KR, Arial',color=INK,size=12),
                      paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)')
    if title:fig.update_layout(title=dict(text=title,font=dict(size=14)))
    st.plotly_chart(fig,use_container_width=True,config={'displaylogo':False})


@st.cache_data(show_spinner='공개 FDA 데이터 불러오는 중…')
def cases():return load_cases()

@st.cache_data(show_spinner='과거 신고 패턴을 학습하는 중…',max_entries=12)
def fitted(cohort:str,types:tuple[str,...],query:str,contamination:float):
    src=filter_cases(cases(),cohort=cohort,types=list(types),product_query=query)
    monthly=monthly_counts(src)
    return detect_signals(monthly,contamination=contamination)


def named_export(df:pd.DataFrame)->bytes:
    return df.to_csv(index=False).encode('utf-8-sig')


def general_notice():
    st.markdown('''<div class="info-panel"><span class="warningtag">해석 유의</span>
    <b>신고 건수 ≠ 발생률 ≠ 제품 위험도.</b> FDA 신고는 미검증 자료이며 제품과 반응 사이의
    인과관계가 입증된 것이 아닙니다. 제품 판매량·사용자 수라는 분모가 없어 제품 간 위험을 비교할 수 없습니다.
    본 앱의 AI는 <b>신고 패턴 변화</b>만 탐지합니다.</div>''',unsafe_allow_html=True)


auth_gate()
raw=cases()
with (BASE/'data'/'source_info.json').open(encoding='utf-8') as ff: SOURCE=json.load(ff)

with st.sidebar:
    st.markdown('## ◈ BCR / SIGNAL DESK')
    st.caption('Cosmetic reporting intelligence | 학부 AI Business')
    page=st.radio('WORKSPACE', ['01 · 현황 브리핑','02 · AI 신고 신호','03 · 검토 우선순위','04 · 데이터 편중 점검','05 · 설명서 / 방법론'],label_visibility='collapsed')
    st.divider()
    cohort=st.selectbox('분석 대상', ['파우더 명칭 제외','전체','파우더 명칭 포함'],index=0,
        help='파우더라는 제품명 키워드가 83% 이상을 차지하여 기본은 해당 사례를 제외합니다. 이는 안전성 판단이 아니라 표본 편중 점검용입니다.')
    report_types=st.multiselect('신고 접수 유형',sorted(raw['report_type'].unique()),
                                default=sorted(raw['report_type'].unique()))
    query=st.text_input('의심 제품명 검색 (선택)',placeholder='예: Shampoo / Wen',
                       help='제품명은 FDA 원문 그대로 검색하며, 동일 제품의 다른 표기는 통합하지 않습니다.')
    st.divider()
    period_start=st.date_input('화면 표시 시작',pd.Timestamp('2024-08-01').date(),
                               min_value=pd.Timestamp('2017-01-01').date(),max_value=pd.Timestamp(LAST_COMPLETE_MONTH).date())
    period_end=st.date_input('화면 표시 종료',pd.Timestamp('2025-07-31').date(),
                             min_value=pd.Timestamp('2017-01-01').date(),max_value=(pd.Timestamp(LAST_COMPLETE_MONTH)+pd.offsets.MonthEnd(0)).date())
    contamination=st.slider('AI 이상치 민감도 (탐색용)',0.03,0.15,0.07,0.01,
                            help='Isolation Forest contamination: 학습 구간에서 이상치로 간주할 비율 가정. 실제 신고 발생 확률이 아닙니다.')
    if st.button('로그아웃',use_container_width=True):
        st.session_state['authenticated']=False;st.rerun()
    st.caption(f"FDA 원본 업데이트: {SOURCE['source_last_updated']}\n\n데이터 마지막 접수일: {SOURCE['date_max']}")

if not report_types:
    st.warning('왼쪽 메뉴에서 최소 한 개의 신고 접수 유형을 선택해 주세요.');st.stop()
if period_start>period_end:
    st.error('시작 날짜가 종료 날짜보다 늦습니다.');st.stop()

model_df=filter_cases(raw,cohort=cohort,types=report_types,product_query=query)
view_df=filter_cases(model_df,cohort='전체',start_date=str(period_start),end_date=str(period_end))
result=fitted(cohort,tuple(sorted(report_types)),query,contamination)
scored=result.evaluated
window=scored[(scored['month'].dt.date>=period_start.replace(day=1)) &
              (scored['month'].dt.date<=period_end.replace(day=1))].copy()
signals=window[window['review_signal']].copy()
if len(signals):
    signals['priority_score']=(signals['anomaly_score'].clip(lower=0)
          * (signals['n_cases']+1).apply(__import__('math').log)
          * signals['ratio'].clip(lower=1).apply(__import__('math').log1p))
    signals=signals.sort_values('priority_score',ascending=False)

st.markdown('''<div class="hero"><div class="eyebrow">BEAUTY BUSINESS × MACHINE LEARNING</div>
<h1>BEAUTY CRISIS ROOM</h1>
<p>화장품 신고의 <b>변화</b>를 찾고, <b>왜 확인해야 하는지</b> 보여주는 데이터 기반 검토 워크벤치.<br>
기존 FDA 데이터를 다시 학습하지 않고도 과거 패턴과 최근 관측을 구분해 탐색합니다.</p></div>''',unsafe_allow_html=True)
general_notice()
if query.strip():
    st.info(f'선택한 제품명 검색어: 「{query.strip()}」 — 동일 이름의 다른 표기가 포함되지 않을 수 있습니다. 데이터가 적으면 AI 분석이 자동 보류됩니다.')
if not result.trained and page in ('02 · AI 신고 신호','03 · 검토 우선순위'):
    st.warning('AI 학습 보류: '+result.reason+' 다른 신고 유형 또는 검색 필터를 선택하면 학습이 가능할 수 있습니다.')

if page.startswith('01'):
    section_head('신고 현황 브리핑','선택한 기간·표본의 신고 기록 수를 분석합니다. 범주 중복을 고려한 사례 단위 집계입니다.')
    n_total=len(view_df)
    now_counts=monthly_counts(model_df)
    last_month=now_counts.groupby('month')['n_cases'].sum() # category multi-count; do not show as total
    cs=[len(model_df),n_total,int(view_df['report_id'].nunique()),len(signals)]
    cols=st.columns(4)
    for col,(label,val,help_) in zip(cols,[('선택 표본 전체 신고',cs[0],'선택 표본 전체 기간'),('화면 기간 신고',cs[1],'신고번호별 1건'),('중복 제거 신고',cs[2],'현재 화면 기간의 고유 신고번호'),('AI 검토 신호',cs[3],'화면 기간의 월 × 카테고리 단위')]):
        col.metric(label,f'{val:,}',help=help_)
    if view_df.empty:
        st.warning('필터에 해당하는 신고 기록이 없습니다.');st.stop()
    monthly_case=view_df.assign(month=view_df['received_date'].dt.to_period('M').dt.to_timestamp()).groupby('month')['report_id'].nunique().reset_index(name='건수')
    c1,c2=st.columns([1.6,1])
    with c1:
        fig=px.area(monthly_case,x='month',y='건수',color_discrete_sequence=[BLUE],markers=True)
        fig.update_traces(fillcolor='rgba(108,135,244,.18)')
        report_chart(fig,'월별 고유 신고 건수')
    with c2:
        n_types=view_df['report_type'].value_counts().reset_index();n_types.columns=['접수 유형','건수']
        fig=px.pie(n_types,values='건수',names='접수 유형',hole=.58,color_discrete_sequence=PALETTE)
        report_chart(fig,'신고 접수 유형 구성')
    section_head('어떤 반응 용어가 많이 언급됐을까?','한 신고에 여러 반응이 기록될 수 있으므로, 유형별 건수의 합계는 전체 신고 건수와 다를 수 있습니다.')
    exploded=view_df.assign(category=view_df['reaction_groups'].str.split(' | ',regex=False)).explode('category')
    by_cat=exploded.groupby('category')['report_id'].nunique().sort_values().reset_index(name='신고 건수')
    fig=px.bar(by_cat,x='신고 건수',y='category',orientation='h',color='category',color_discrete_sequence=PALETTE)
    fig.update_layout(showlegend=False,yaxis_title='')
    report_chart(fig,height=370)
    st.download_button('현재 선택한 익명화 신고 목록 CSV',named_export(view_df),file_name='cosmetic_cases_selected.csv',mime='text/csv')
    st.caption('제품이나 반응 용어의 출현 빈도는 해당 제품의 안전성·부작용 발생률을 의미하지 않습니다.')

elif page.startswith('02'):
    section_head('AI SIGNAL DETECTOR','Isolation Forest를 2018~2022년 월별 신고 패턴에 학습하고, 2023년 이후 구간을 학습 없이 평가합니다.')
    a,b,c=st.columns(3)
    a.metric('AI 모형 학습 월×범주',f'{result.train_count:,}')
    b.metric('모형 검증 기간 신호',f'{int(result.evaluated["review_signal"].sum()):,}' if result.trained else '모형 보류')
    c.metric('현재 표시 기간 신호',f'{len(signals):,}' if result.trained else '-')
    st.markdown('''<div class="info-panel"><span class="labeltag">MODEL LOGIC</span>
    월별 신고건수와 직전 6개월 평균의 차이, 전년 동월 대비 변화, 월별 계절성을 이용합니다.
    <b>모델이 특이하다고 본 경우 중 신고가 실제로 증가한 구간만</b> 검토 신호로 표시합니다.
    신호는 '증가 탐지'이지 원인 분석·유해성 판정이 아닙니다.</div>''',unsafe_allow_html=True)
    cats=st.multiselect('그래프에 표시할 반응 범주',CATEGORIES,default=['피부 자극·발적','탈모·모발'])
    if cats:
        grid=result.all_months.copy()
        trend=grid[(grid['month'].dt.date>=period_start.replace(day=1)) & (grid['month'].dt.date<=period_end.replace(day=1)) & grid['category'].isin(cats)]
        if not trend.empty:
            fig=px.line(trend,x='month',y='n_cases',color='category',markers=True,
                        color_discrete_sequence=PALETTE,labels={'n_cases':'월별 신고 건수','month':'접수 월','category':'반응 범주'})
            hit=signals[signals['category'].isin(cats)]
            if len(hit):
                fig.add_trace(go.Scatter(x=hit['month'],y=hit['n_cases'],mode='markers',name='AI 검토 신호',
                  marker=dict(symbol='diamond',size=14,color='#F0637E',line=dict(width=2,color='white'))))
            report_chart(fig,'범주별 신고 추이 및 검토 신호',height=395)
    if signals.empty:
        st.info('선택한 기간·필터에서 검토 신호가 없습니다. 이는 제품의 안전성을 보증하는 의미가 아닙니다.')
    else:
        pretty=signals[['month','category','n_cases','baseline_6m','ratio','anomaly_score']].copy()
        pretty['month']=pretty['month'].dt.strftime('%Y-%m')
        pretty.columns=['접수월','반응 범주','이번 달 신고','전 6개월 월평균','평균 대비 배율','AI 특이도 점수']
        st.dataframe(pretty.style.format({'전 6개월 월평균':'{:.1f}','평균 대비 배율':'{:.2f}배','AI 특이도 점수':'{:.3f}'}),
                     use_container_width=True,hide_index=True)
        chosen=st.selectbox('AI 탐지 사유 자세히 보기',range(len(signals)),format_func=lambda i:
                            f"{signals.iloc[i]['month']:%Y-%m} | {signals.iloc[i]['category']}")
        s=signals.iloc[chosen]
        st.markdown(f'''<div class="info-panel"><b>검토 사유</b><br>
        <b>{s['month']:%Y년 %m월}</b>의 <b>{s['category']}</b> 관련 신고는
        <b>{int(s['n_cases']):,}건</b>으로, 직전 6개월 월평균
        <b>{s['baseline_6m']:.1f}건</b>의 <b>{s['ratio']:.2f}배</b>입니다.
        Isolation Forest 특이도 점수는 <b>{s['anomaly_score']:.3f}</b>입니다.
        이는 접수량 패턴에 관한 신호이며 원인·제품 위험성에 관한 결론이 아닙니다.</div>''',unsafe_allow_html=True)
        st.download_button('AI 신호 목록 CSV',named_export(pretty),file_name='ai_reporting_signals.csv',mime='text/csv')
    with st.expander('직접 한 추가 실험: 합성 신고 급증에 대한 감지력 비교'):
        st.markdown('검증기간의 일부 관측치에 신고량 3배 증가를 인위적으로 주입하고, AI와 단순 2배 초과 규칙이 얼마나 감지했는지 비교합니다. **실제 위험 분류 정답이 없으므로 정확도·재현율을 의미하지 않습니다.**')
        if st.button('합성 급증 실험 실행',type='secondary'):
            stats=stress_test(result,contamination=contamination)
            if stats['n']:
                st.metric('검증용 인위 급증',f"{stats['n']}개 월×범주")
                cc1,cc2=st.columns(2)
                cc1.metric('AI 감지',f"{stats['ai_detected']}/{stats['n']}")
                cc2.metric('단순 규칙 감지',f"{stats['simple_detected']}/{stats['n']}")
                st.caption('모의 검증 결과. 실제 이상 사례의 라벨이 없으므로 AI의 실전 우수성을 보증하지 않습니다.')
            else:st.warning('실험에 사용할 만한 검증 관측치가 부족합니다.')

elif page.startswith('03'):
    section_head('ACTION PRIORITY / 검토 큐','가장 특이한 월×반응 범주에 연결되는 실제 신고 원자료부터 살펴볼 수 있도록 큐를 구성합니다.')
    cap=st.slider('담당자가 오늘 검토할 수 있는 신고 건수',5,60,15,5)
    queue=triage_queue(model_df,signals,capacity=cap)
    c1,c2,c3=st.columns(3)
    c1.metric('검토 여력',f'{cap}건')
    c2.metric('선정된 신고',f'{len(queue)}건')
    c3.metric('참고 신호 범주',f'{signals["category"].nunique()}개' if len(signals) else '0개')
    if queue.empty:
        st.info('검토 신호에 해당하는 신고가 없습니다. 좌측 기간이나 신고 유형을 넓혀 보세요.')
    else:
        out=queue.rename(columns={'report_id':'신고번호','received_date':'접수일','suspect_products':'신고에 언급된 제품',
              'reaction_terms':'기록된 반응 용어','signal_category':'연결된 신호 범주',
              'signal_month':'신호 월','queue_score':'우선순위 점수','reason':'검토 근거'})
        st.dataframe(out,hide_index=True,use_container_width=True,height=min(600,50+len(out)*38))
        st.download_button('담당자 검토 큐 CSV 저장',named_export(out),file_name='review_queue.csv',mime='text/csv')
        st.caption('우선순위 점수는 관측된 신고 증가에 대한 내부 업무 점수입니다. 신고자의 중증도나 제품 안전성 점수가 아닙니다.')
        st.markdown('#### 사람이 최종 확인해야 할 내용')
        st.write('① 제품명 원문과 중복 여부 확인 → ② 동일 시기·유형 신고의 보고 맥락 점검 → ③ 언론·제도 변화 가능성 검토 → ④ 전문 담당자의 별도 검증으로 이어집니다.')
    st.markdown('''<div class="info-panel"><b>업무 적용 가설</b> : 동일한 인력이라도 신고량이 급증한
    범주에 연관된 기록부터 열람하도록 하면, 일괄 나열 방식보다 신속하게 특이 구간을 발견할 수 있습니다.
    이는 작업 순서 제안이며, 업무 시간 절감 효과는 실증하지 않았습니다.</div>''',unsafe_allow_html=True)

elif page.startswith('04'):
    section_head('DATA BIAS AUDIT','신고량 변동을 해석하기 전에 표본 편중과 집계 단위를 검토합니다.')
    audit=data_audit(raw)
    ca,cb,cc,cd=st.columns(4)
    ca.metric('원본 고유 신고',f"{audit['unique_ids']:,}")
    cb.metric('파우더 명칭 신고',f"{audit['powder']:,}")
    cc.metric('전체 대비 파우더',f"{audit['powder']/audit['total']*100:.1f}%")
    cd.metric('여러 제품이 언급된 신고',f"{audit['multi_product']:,}")
    p=pd.DataFrame({'집단':['파우더 명칭 포함','그 외'],'건수':[audit['powder'],audit['non_powder']]})
    c1,c2=st.columns([1,1])
    with c1:report_chart(px.pie(p,names='집단',values='건수',hole=.6,color_discrete_sequence=[PINK,TEAL]),'표본 구성 (의심 제품명 키워드 기준)')
    with c2:
        years=raw.assign(year=raw['received_date'].dt.year).groupby(['year','powder_named'])['report_id'].nunique().reset_index(name='n')
        years['집단']=years['powder_named'].map({True:'파우더 명칭 포함',False:'그 외'})
        fig=px.bar(years[years['year']>=2015],x='year',y='n',color='집단',barmode='stack',color_discrete_map={'파우더 명칭 포함':PINK,'그 외':TEAL})
        fig.update_layout(xaxis_title='접수 연도',yaxis_title='신고 건수')
        report_chart(fig,'신고 시계열의 구성 변화')
    st.markdown('''<div class="info-panel"><b>직접 발견한 데이터 편중</b><br>
    전체 85,511건 중 71,583건(83.7%)의 의심 제품명에 'powder', 'talc' 또는 'shower to shower'가 들어갑니다.
    이 집단이 연도별 신고 추이를 좌우할 수 있어, 기본 분석에서는 제외하고 별도 비교할 수 있도록 했습니다.
    <b>키워드 제외는 인과성·실제 성분을 판정한 결과가 아닙니다.</b></div>''',unsafe_allow_html=True)
    st.write('**분석 정확성을 높이기 위한 확인 사항**')
    st.write('• 신고번호 기준 중복 제거 / 한 신고에 여러 의심 제품 포함 가능 / 한 신고에 여러 반응 범주 포함 가능')
    st.write('• 2025년 8월은 월말까지 온전히 기록되었다고 확신할 수 없어 AI 평가에서 제외')
    st.write('• 보고 제도와 접수 유형이 달라지는 구간은 실제 발생 추이와 혼동될 수 있어 필터로 비교 가능')
    st.write('• 해당 자료는 제품 판매수량과 소비자 수가 없어 신고 발생률이나 제품 간 위험도를 계산할 수 없음')
    st.json({k:v for k,v in SOURCE.items() if k!='limitations'},expanded=False)

else:
    section_head('서비스 안내 / 분석 방법','학습용 AI Business 프로젝트 · 사용설명서 · 비즈니스 적용 가설')
    st.markdown('''### 1. 사용 목적
FDA의 화장품 이상반응 신고 기록을 **월별 신고 유형**으로 정리하고, 과거 패턴과 달라진 지점을
Isolation Forest로 탐지해 직원이 검토할 신고를 추천합니다. 제품 안전성이나 의학적 원인을 판정하지 않습니다.

### 2. 5단계 업무 흐름
1. **분석 대상 선택** — 기본은 파우더 명칭 제외, 또는 전체/파우더 명칭 포함 비교
2. **기간·접수 유형·제품명 필터** — 신고 접수 기록을 분류해 보기
3. **AI 신호 확인** — 전 6개월 기준선과 AI가 발견한 이상 구간 검토
4. **검토 큐 생성** — 하루 가능한 검토 건수를 입력해 우선순위 목록 만들기
5. **CSV 저장·후속 확인** — 기록을 직접 살펴보고 별도 업무 판단에 활용

### 3. 모델 구성
- 데이터: openFDA Cosmetic Adverse Events, 최초 접수일을 사용합니다.
- 원시 데이터: **85,511건** / 소스 메타데이터 업데이트: **2026-12-16**
- 분석 단위: **월 × 반응 범주** / 한 신고는 여러 범주에 포함될 수 있습니다.
- 모델 학습: **2018-01 ~ 2022-12** / 평가: **2023-01 ~ 2025-07**
- 2025-08은 불완전한 마지막 달 가능성을 고려해 평가에서 제외합니다.
- 특징량: 직전 6개월 대비 로그 증감, 규모를 고려한 변화, 전년동월 로그 변화, 월별 계절성
- AI: **RobustScaler + IsolationForest** / 기본 contamination=0.07, random_state=42
- 추가 규칙: **AI 이상치이면서 3건 이상 + 최근 6개월 평균 대비 1.3배 이상**이면 검토 신호
- 검증: 일부 검증 데이터에 **합성 3배 급증**을 삽입하여 단순 2배 규칙과 탐지 수 비교

### 4. 비즈니스 가치와 차별성
일반적인 신고량 차트에 머무르지 않고, **데이터 편중 진단 → 이상 신호 해석 → 인력 제약이 있는 검토 큐**로
이어집니다. 직관적인 5개 화면과 담당자용 CSV 저장 기능을 제공하며 외부 유료 AI API 없이 실행할 수 있습니다.

### 5. 반드시 고려할 한계
- 과거 신고 기록은 검증되지 않았으며 **의심 제품과 이상반응 사이의 인과관계는 확인되지 않습니다.**
- 신고 횟수는 인구·사용자 대비 발생률이 아니고, 제품 위험 비교나 의료적 의사결정에 사용할 수 없습니다.
- `contamination`은 탐지 민감도 가정이지 실제 위험 발생 확률이 아닙니다.
- 합성 급증 실험은 인공적으로 넣은 변화를 찾는 시험이며 실제 위험 사례에 대한 정확도·재현율이 아닙니다.
- FDA 신고 체계나 언론 보도의 변화가 모델에 이상징후로 나타날 수 있습니다.
''')
    st.link_button('FDA 공식 데이터 문서',SOURCE['source_url'])
    st.link_button('FDA 데이터 해석 유의사항','https://fis.fda.gov/extensions/FPD-FAQ-OCAC/FPD-FAQ-OCAC.html')
    st.caption('프로젝트는 교육 목적의 비즈니스 의사결정 지원 데모입니다. 의료 자문 또는 제품 안전성 평가 서비스가 아닙니다.')

st.divider()
st.caption('BEAUTY CRISIS ROOM · OpenFDA cosmetic adverse event snapshot · Study project · Signal detection ≠ causation / safety verdict')
