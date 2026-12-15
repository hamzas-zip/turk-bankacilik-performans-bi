"""Fetch official KAP UFRS quarterly financial statements for Türkiye's Big 6 banks."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Dict, List, Tuple

import duckdb
import pandas as pd
import requests

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = PROJECT_ROOT / "data" / "turk_bankacilik.duckdb"

API_URL = "https://www.isyatirim.com.tr/_layouts/15/IsYatirim.Website/Common/Data.aspx/MaliTablo"

BANKS: List[Dict[str, str]] = [
    {"ticker": "GARAN", "bank_name": "Garanti BBVA", "ownership_group": "Özel Mevduat", "scale_tier": "Büyük Ölçek Özel"},
    {"ticker": "AKBNK", "bank_name": "Akbank", "ownership_group": "Özel Mevduat", "scale_tier": "Büyük Ölçek Özel"},
    {"ticker": "ISCTR", "bank_name": "Türkiye İş Bankası", "ownership_group": "Özel Mevduat", "scale_tier": "Büyük Ölçek Özel"},
    {"ticker": "YKBNK", "bank_name": "Yapı Kredi", "ownership_group": "Özel Mevduat", "scale_tier": "Büyük Ölçek Özel"},
    {"ticker": "VAKBN", "bank_name": "VakıfBank", "ownership_group": "Kamu Mevduat", "scale_tier": "Kamu Sermayeli"},
    {"ticker": "HALKB", "bank_name": "Halkbank", "ownership_group": "Kamu Mevduat", "scale_tier": "Kamu Sermayeli"},
]

# 16 periods from 2022/12 to 2026/9 so 2023-Q1..2026-Q3 all have opening equity/assets & YoY baselines
PERIOD_BATCHES: List[List[Tuple[int, int]]] = [
    [(2026, 9), (2026, 6), (2026, 3), (2025, 12)],
    [(2025, 9), (2025, 6), (2025, 3), (2024, 12)],
    [(2024, 9), (2024, 6), (2024, 3), (2023, 12)],
    [(2023, 9), (2023, 6), (2023, 3), (2022, 12)],
]


def fetch_bank_ufrs(session: requests.Session, ticker: str) -> List[Dict[str, object]]:
    records: List[Dict[str, object]] = []
    for batch in PERIOD_BATCHES:
        params: Dict[str, str] = {
            "companyCode": ticker,
            "exchange": "TRY",
            "financialGroup": "UFRS",
        }
        for idx, (yr, prd) in enumerate(batch, start=1):
            params[f"year{idx}"] = str(yr)
            params[f"period{idx}"] = str(prd)

        resp = session.get(API_URL, params=params, timeout=25)
        resp.raise_for_status()
        payload = resp.json()
        rows = payload.get("value") or []
        for item in rows:
            item_code = str(item.get("itemCode", "")).strip()
            desc_tr = str(item.get("itemDescTr", "")).strip()
            desc_en = str(item.get("itemDescEng", "")).strip()
            for idx, (yr, prd) in enumerate(batch, start=1):
                raw_val = item.get(f"value{idx}")
                val_num = None
                if raw_val not in (None, ""):
                    try:
                        val_num = float(raw_val)
                    except (TypeError, ValueError):
                        val_num = None
                records.append(
                    {
                        "ticker": ticker,
                        "fiscal_year": yr,
                        "fiscal_month": prd,
                        "period_code": f"{yr}-Q{prd // 3}",
                        "item_code": item_code,
                        "item_desc_tr": desc_tr,
                        "item_desc_en": desc_en,
                        "amount_try": val_num,
                    }
                )
        time.sleep(0.35)
    return records


def run_ingestion() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 (Portfolio-Banking-BI/1.0)"})

    all_rows: List[Dict[str, object]] = []
    for b in BANKS:
        ticker = b["ticker"]
        bank_rows = fetch_bank_ufrs(session, ticker)
        print(f"[KAP-UFRS] {ticker}: fetched {len(bank_rows):,} statement cells")
        all_rows.extend(bank_rows)

    df_raw = pd.DataFrame(all_rows)
    df_meta = pd.DataFrame(BANKS)

    con = duckdb.connect(str(DB_PATH))
    con.execute("CREATE SCHEMA IF NOT EXISTS raw;")
    con.register("df_raw_view", df_raw)
    con.register("df_meta_view", df_meta)
    con.execute("CREATE OR REPLACE TABLE raw.kap_ufrs_statements AS SELECT * FROM df_raw_view;")
    con.execute("CREATE OR REPLACE TABLE raw.bank_metadata AS SELECT * FROM df_meta_view;")
    cnt = con.execute("SELECT COUNT(*) FROM raw.kap_ufrs_statements WHERE amount_try IS NOT NULL").fetchone()[0]
    con.close()
    print(f"[DONE] Loaded {cnt:,} non-null UFRS cells into {DB_PATH}")


if __name__ == "__main__":
    run_ingestion()
