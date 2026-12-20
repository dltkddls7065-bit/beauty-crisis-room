# BEAUTY CRISIS ROOM
### AI 기반 화장품 신고 패턴 탐지 및 검토 큐 | AI Business Term Project

**서비스 성격:** openFDA에 등록된 화장품 관련 이상반응 신고 기록의 **월별 접수 패턴**을 AI로 탐지하고, 품질관리 담당자가 확인할 신고를 정리하는 교육용 B2B 의사결정 지원 도구입니다. **제품 안전 판정, 의학적 진단, 인과관계 판단, 실제 발생률 추정 도구가 아닙니다.**

## 1. 즉시 실행 방법

`data/cosmetic_cases.csv.gz`는 사용자가 제공한 openFDA 원본 ZIP에서 실제로 전처리한 파일로 이미 포함되어 있습니다. 원본 ZIP 없이 웹앱을 실행할 수 있습니다.

```bash
pip install -r requirements.txt
```

로컬에서는 `.streamlit/secrets.toml.example`을 `.streamlit/secrets.toml`로 복사하고 **이번 과제에서 지정한 비밀번호 `kmis`**를 `APP_PASSWORD`에 설정합니다. 이 파일은 `.gitignore`에 들어 있으며 GitHub에 업로드하지 않습니다.

```bash
streamlit run app.py
```

터미널에 표시되는 `http://localhost:8501`에 접속해 비밀번호를 입력합니다.

## 2. Streamlit Community Cloud 배포

1. GitHub에 저장소를 하나 만들고 이 폴더의 파일을 업로드합니다. 단, `.streamlit/secrets.toml`은 제외합니다.
2. [Streamlit Community Cloud](https://share.streamlit.io/)에서 `Create app`을 선택하고 저장소를 연결합니다.
3. 메인 파일을 **`app.py`**로 지정합니다.
4. Cloud의 **Advanced settings → Secrets**에 아래 TOML을 추가합니다.
   ```toml
   APP_PASSWORD = "kmis"
   ```
5. 게시 후 발급된 `https://<your-app>.streamlit.app` 링크로 접속해 확인합니다.
6. **실제 배포한 URL과 화면 캡처를 PPT 보고서에 넣고**, PPTX/PDF 및 `.py`/코드 PDF와 함께 제출합니다.

**아직 URL은 발급되지 않았습니다.** 이 코드만으로 외부 공개 웹주소가 자동 생성되지는 않습니다.

## 3. 작업 화면

| 탭 | 목적 | 실제 구현 기능 |
| --- | --- | --- |
| 01 · 현황 브리핑 | FDA 접수 현황 조회 | 월별 신고, 반응 유형, 접수 유형, CSV 내려받기 |
| 02 · AI 신고 신호 | AI 기반 변화 탐지 | Isolation Forest, 과거 6개월 비교, 신호 원인, 민감도, 합성 급증 시험 |
| 03 · 검토 우선순위 | 제한된 인력의 검토 순서 지원 | 하루 처리건수 입력, 중복 제거, 원문 용어 포함 검토 큐, CSV |
| 04 · 데이터 편중 점검 | 보고량 편중의 착시 확인 | 파우더 명칭 vs 기타 연도별 분해, 다중 제품·범주 건수 |
| 05 · 설명서/방법론 | 분석 방식과 한계 공개 | 모델, 기간, 출처, 주의사항 명시 |

## 4. 데이터 계보 및 해석의 주의점

- 출처: [openFDA Cosmetic Adverse Events bulk download](https://open.fda.gov/apis/cosmetic/event/download/)
- 제출받은 ZIP 원본의 메타데이터 업데이트: **2026-12-16**
- 신고번호가 유일한 원본 레코드 **85,511건**, 최초 접수일 **2001-08-09 ~ 2025-08-29**
- 대상자 개인정보(나이·성별)는 파생 데이터에 포함하지 않았습니다.
- **71,583건(83.71%)**에 의심 제품명에 `powder`, `talc`, `shower to shower` 문자열이 있습니다.
- 키워드에 포착된 것이 '실제 탈크 성분 포함' 또는 제품의 부작용 원인을 뜻하지 않습니다.
- 전체 신고 중 **45,756건**에는 의심 제품명이 2개 이상 있습니다. 제품별 건수를 단순 합산하면 이중 집계될 수 있습니다.
- 한 신고에 여러 반응이 기록될 수 있으므로 범주별 건수 합계를 전체 신고 건수처럼 해석할 수 없습니다.
- 신고 제도 변경, 언론 관심, 중복 접수, 미보고 사례가 존재할 수 있습니다.
- 제품별 판매량·사용자 수 분모가 없어 실제 위험도 또는 이상반응 발생률을 계산할 수 없습니다.

## 5. AI 설계와 실험

1. FDA 신고를 **접수 월 × 반응 유형**으로 집계합니다. 여러 반응을 포함한 신고는 각 범주에서 1회씩만 집계합니다.
2. 이전 6개월 평균 대비 변화, 전년동월 변화, 계절성 등 5개 특징을 생성합니다.
3. **2018~2022년 데이터만** 사용해 `RobustScaler` 및 `IsolationForest`를 학습합니다.
4. 2023~2025-07의 미학습 구간에 모델을 적용합니다. 마지막 2025년 8월은 완전한 월로 보기 어려워 제외했습니다.
5. 모델이 이상값으로 보고 `3건 이상`, `이전 6개월 평균 대비 1.3배 이상` 증가한 지점에만 **검토 신호** 표시합니다.
6. `contamination` 슬라이더로 탐지 민감도를 비교합니다. 값은 '실제 위험발생 확률'이 아닙니다.
7. 검증 기간 일부 월별 관측치에 **인공적으로 3배 증가**를 주입해 AI와 단순 2배 이상 규칙의 탐지 수를 비교합니다. 이것은 실제 신고 위험 정답에 대한 모델 정확도가 아닙니다.

## 6. 개발자 재현 및 테스트

```bash
# 원본 ZIP으로 전처리를 다시 수행하려면
python prepare_data.py --zip /path/to/cosmetic-event-0001-of-0001.json.zip

# 실데이터 분석 결과·그래프 재생성
python run_analysis.py

# 테스트 실행
pytest -q tests/test_pipeline.py
```

본 환경에서 7개의 핵심 Python 분석/검토 큐 자동 테스트를 통과했습니다. **Streamlit 패키지 설치가 차단되어 실제 웹브라우저 화면 실행은 아직 검증하지 못했습니다.** 배포 후 UI 검증이 필요합니다.

## 7. 제출/발표 때 강점이 되는 핵심 스토리

**'AI 모델 하나 붙이기'가 아니라, 표본 편중(83.7%)을 발견한 뒤 분석 집단을 분리하고, 과거와 미래를 엄격히 구분해 모델을 평가하고, 하루 검토할 수 있는 업무량으로 우선순위를 제안하는 업무 도구**를 구현했습니다. 합성 급증 감지 시험에서는 단순 규칙이 AI보다 다소 높게 나오는 결과까지 그대로 제시하여 모델의 한계도 숨기지 않았습니다.

## 8. 참고

- [openFDA Cosmetic Adverse Events](https://open.fda.gov/apis/cosmetic/event/)
- [FDA Reporting Data Limitations](https://fis.fda.gov/extensions/FPD-FAQ-OCAC/FPD-FAQ-OCAC.html)
- [Streamlit Cloud Deployment](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)
- [Streamlit Secrets Management](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management)
