#!/usr/bin/env python3
"""Download monthly Seoul/Gyeonggi apartment sale records from MOLIT's API."""

from __future__ import annotations

import argparse
import csv
import gzip
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path


API_URL = "https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade"
ROOT = Path(__file__).resolve().parents[1]
REGIONS_FILE = ROOT / "data" / "regions_seoul_gyeonggi.csv"
OUTPUT_DIR = ROOT / "data" / "transactions"
ROWS_PER_PAGE = 1000
PAUSE_SECONDS = 0.12
RETRY_COUNT = 5

FIELDS = [
    "지역코드", "지역명", "계약년월", "거래금액", "건축년도", "년", "월", "일",
    "아파트", "전용면적", "층", "법정동", "지번", "도로명", "해제여부",
    "해제사유발생일", "중개사소재지", "거래유형", "등기일자", "동",
]


def month_range(start: str, end: str):
    sy, sm = int(start[:4]), int(start[4:])
    ey, em = int(end[:4]), int(end[4:])
    while (sy, sm) <= (ey, em):
        yield f"{sy:04d}{sm:02d}"
        sm += 1
        if sm == 13:
            sy, sm = sy + 1, 1


def previous_month() -> str:
    today = date.today()
    year, month = today.year, today.month - 1
    if month == 0:
        year, month = year - 1, 12
    return f"{year:04d}{month:02d}"


def fetch_page(service_key: str, lawd_cd: str, deal_ymd: str, page_no: int) -> bytes:
    params = urllib.parse.urlencode(
        {
            "serviceKey": service_key,
            "LAWD_CD": lawd_cd,
            "DEAL_YMD": deal_ymd,
            "pageNo": page_no,
            "numOfRows": ROWS_PER_PAGE,
        }
    )
    request = urllib.request.Request(
        f"{API_URL}?{params}", headers={"User-Agent": "PyBegin-apt-trade-archive/1.0"}
    )
    for attempt in range(RETRY_COUNT):
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt == RETRY_COUNT - 1:
                raise RuntimeError(f"API 요청 실패 ({lawd_cd}, {deal_ymd}): {exc}") from exc
            time.sleep(2 ** attempt)
    raise AssertionError("unreachable")


def parse_page(payload: bytes):
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise RuntimeError(f"API가 올바른 XML을 반환하지 않았습니다: {exc}") from exc

    result_code = root.findtext(".//header/resultCode")
    result_msg = root.findtext(".//header/resultMsg")
    if result_code and result_code not in {"00", "000"}:
        raise RuntimeError(f"국토부 API 오류 {result_code}: {result_msg}")

    total_text = root.findtext(".//body/totalCount") or "0"
    try:
        total_count = int(total_text)
    except ValueError as exc:
        raise RuntimeError(f"API totalCount 값이 예상과 다릅니다: {total_text!r}") from exc

    items = []
    for item in root.findall(".//body/items/item"):
        record = {child.tag: (child.text or "").strip() for child in item}
        if record:
            items.append(record)
    return items, total_count


def fetch_region_month(service_key: str, lawd_cd: str, region_name: str, deal_ymd: str):
    records = []
    page_no = 1
    total_count = None
    while total_count is None or len(records) < total_count:
        payload = fetch_page(service_key, lawd_cd, deal_ymd, page_no)
        page_records, total_count = parse_page(payload)
        for record in page_records:
            row = {field: record.get(field, "") for field in FIELDS}
            row["지역코드"] = lawd_cd
            row["지역명"] = region_name
            row["계약년월"] = deal_ymd
            records.append(row)
        if not page_records:
            break
        page_no += 1
        time.sleep(PAUSE_SECONDS)
    return records


def read_regions():
    with REGIONS_FILE.open(encoding="utf-8-sig", newline="") as f:
        regions = list(csv.DictReader(f))
    if not regions:
        raise RuntimeError(f"지역 목록이 비어 있습니다: {REGIONS_FILE}")
    return regions


def save_month(deal_ymd: str, records: list[dict]) -> Path | None:
    if not records:
        print(f"{deal_ymd}: 거래 자료 없음")
        return None

    records.sort(key=lambda row: (row["지역코드"], row["법정동"], row["아파트"], row["년"], row["월"], row["일"]))
    output_path = OUTPUT_DIR / f"{deal_ymd[:4]}-{deal_ymd[4:]}.csv.gz"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    import io

    text = io.StringIO(newline="")
    writer = csv.DictWriter(text, fieldnames=FIELDS, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(records)
    compressed = gzip.compress(text.getvalue().encode("utf-8-sig"), mtime=0)
    temporary = output_path.with_suffix(output_path.suffix + ".tmp")
    temporary.write_bytes(compressed)
    temporary.replace(output_path)
    print(f"{deal_ymd}: {len(records):,}건 → {output_path.relative_to(ROOT)}")
    return output_path


def download_month(service_key: str, deal_ymd: str, regions: list[dict]):
    all_records = []
    for region in regions:
        lawd_cd = region["lawd_cd"].strip()
        region_name = region["region_name"].strip()
        batch = fetch_region_month(service_key, lawd_cd, region_name, deal_ymd)
        all_records.extend(batch)
        print(f"  {region_name}: {len(batch):,}건")
        time.sleep(PAUSE_SECONDS)
    save_month(deal_ymd, all_records)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--month", help="수집할 계약년월 (YYYYMM)")
    group.add_argument("--year", type=int, help="수집할 연도")
    group.add_argument("--range", nargs=2, metavar=("START_YYYYMM", "END_YYYYMM"), help="월 범위 수집")
    parser.add_argument("--service-key", default=os.environ.get("MOLIT_SERVICE_KEY"))
    args = parser.parse_args()

    if not args.service_key:
        print("오류: MOLIT_SERVICE_KEY 환경변수가 필요합니다.", file=sys.stderr)
        return 2

    if args.month:
        months = [args.month]
    elif args.year:
        months = list(month_range(f"{args.year}01", f"{args.year}12"))
    else:
        start, end = args.range
        months = list(month_range(start, end))

    if any(len(month) != 6 or not month.isdigit() or not 1 <= int(month[4:]) <= 12 for month in months):
        parser.error("월은 YYYYMM 형식이어야 합니다 (예: 202001)")

    regions = read_regions()
    print(f"지역 {len(regions)}곳, 월 {len(months)}개 수집")
    for deal_ymd in months:
        download_month(args.service_key, deal_ymd, regions)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
