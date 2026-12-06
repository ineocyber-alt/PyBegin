# PyBegin: 서울·경기 아파트 매매 실거래 자료

국토교통부 아파트 매매 실거래가 API에서 서울특별시 25개 자치구와 경기도 31개 시·군의 자료를 내려받아 월별 압축 CSV로 보관합니다.

## GitHub 준비

저장소의 **Settings → Secrets and variables → Actions**에서 `MOLIT_SERVICE_KEY` 이름으로 공공데이터포털의 일반 인증키를 등록합니다. 인증키는 코드나 저장소 파일에 넣지 않습니다.

Actions 탭에서 **Collect Seoul and Gyeonggi apartment trades → Run workflow**를 선택해 과거 데이터를 채웁니다. 처음에는 한 번에 1개 연도씩 실행하는 것을 권장합니다. 예를 들어 `start_year=2020`, `end_year=2020`으로 실행하고, 이어서 2021년부터 현재 연도까지 반복합니다. 각 실행은 `data/transactions/YYYY-MM.csv.gz` 파일을 저장소에 커밋합니다.

매월 15일 09:15 (한국 시간)에 지난달 자료를 자동 수집합니다. Actions의 기본 `GITHUB_TOKEN`에 저장소 쓰기 권한이 필요하며 이 저장소에는 해당 권한을 주도록 워크플로를 설정했습니다.

## 로컬 실행

```powershell
$env:MOLIT_SERVICE_KEY = "발급받은_인증키"
python scripts/download_apt_trades.py --year 2020
python scripts/download_apt_trades.py --range 202001 202012
python scripts/download_apt_trades.py --month 202001
```

Python 표준 라이브러리만 사용합니다. 저장된 `.csv.gz` 파일은 pandas에서 `pd.read_csv("data/transactions/2020-01.csv.gz")`로 바로 읽을 수 있습니다.

## 자료 및 해석

- 공식 API는 지역코드(`LAWD_CD`)와 계약년월(`DEAL_YMD`) 기준으로 조회합니다.
- 거래 정보는 신고·해제·정정에 따라 나중에 바뀔 수 있습니다. 월별 파일을 다시 수집하면 해당 월 파일을 갱신할 수 있습니다.
- 다운로드는 API 응답자료의 참고용 보관이며 법적 효력이 있는 공식 통계가 아닙니다.
- [국토교통부 아파트 매매 실거래가 API](https://www.data.go.kr/data/15126469/openapi.do)
- [행정구역 시군구 코드표](https://www.law.go.kr/LSW/flDownload.do?flSeq=171117431#page=48)
