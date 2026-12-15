"""Statistical forecast, anomaly scoring, and turnkey Tableau (.twbx/.twb/.xlsx) builder for Turkish Banking BI."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List

import duckdb
import numpy as np
import pandas as pd
from sklearn.linear_model import HuberRegressor

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from shared.tableau_engine import (  # noqa: E402
    CalcFieldSpec,
    DashboardSpec,
    FieldRef,
    ParameterSpec,
    StoryPointSpec,
    StorySpec,
    WorksheetSpec,
    ZoneSpec,
    compile_tableau_product,
    verify_tableau_product,
)

DB_PATH = PROJECT_ROOT / "data" / "turk_bankacilik.duckdb"
TABLEAU_DIR = PROJECT_ROOT / "tableau"
EXPORTS_DIR = PROJECT_ROOT / "data" / "tableau_exports"


def generate_forecasts_and_anomalies(df_kpis: pd.DataFrame) -> pd.DataFrame:
    """Append statistical 2026-Q4E forecast rows and Z-score anomaly signals per bank."""
    df = df_kpis.sort_values(["bank_code", "period_sort_key"]).copy()
    df["record_type"] = "Gerçekleşen (KAP)"

    # Compute rolling/historical Z-score for Cost of Risk & ROE per bank
    df["cor_zscore"] = df.groupby("bank_code")["cost_of_risk_bps"].transform(
        lambda s: ((s - s.mean()) / (s.std(ddof=0) + 1e-6)).round(2)
    )
    df["roe_zscore"] = df.groupby("bank_code")["roe_annualized_pct"].transform(
        lambda s: ((s - s.mean()) / (s.std(ddof=0) + 1e-6)).round(2)
    )
    df["risk_signal"] = np.where(
        df["cor_zscore"] > 1.35,
        "Yüksek Karşılık Baskısı",
        np.where(df["roe_zscore"] < -1.15, "Marj Daralması İzleme", "Normal Bant"),
    )

    forecast_rows: List[Dict[str, object]] = []
    target_cols = [
        "total_assets_bn",
        "total_loans_bn",
        "total_deposits_bn",
        "total_equity_bn",
        "q_nii_bn",
        "q_swap_adj_nii_bn",
        "q_net_fee_bn",
        "q_provisions_bn",
        "q_opex_bn",
        "q_net_profit_bn",
    ]

    for bank_code, grp in df.groupby("bank_code", sort=False):
        grp = grp.sort_values("period_sort_key").tail(8).reset_index(drop=True)
        x_idx = np.arange(len(grp), dtype=float).reshape(-1, 1)
        next_x = np.array([[float(len(grp))]])
        last = grp.iloc[-1].to_dict()

        preds: Dict[str, float] = {}
        for col in target_cols:
            y = grp[col].astype(float).fillna(0.0).values
            model = HuberRegressor(max_iter=300)
            try:
                model.fit(x_idx, y)
                pred_val = float(model.predict(next_x)[0])
            except Exception:
                pred_val = float(np.mean(y[-3:]))
            # Damped blend with recent 2-quarter mean to avoid runaway extrapolation
            recent_mean = float(np.mean(y[-2:]))
            preds[col] = round(0.55 * pred_val + 0.45 * recent_mean, 2)

        avg_eq = (preds["total_equity_bn"] + float(last["total_equity_bn"])) / 2.0
        avg_as = (preds["total_assets_bn"] + float(last["total_assets_bn"])) / 2.0
        forecast_rows.append(
            {
                "bank_code": bank_code,
                "bank_name": last["bank_name"],
                "ownership_group": last["ownership_group"],
                "fiscal_year": 2026,
                "fiscal_quarter": 4,
                "period_code": "2026-Q4E",
                "period_sort_key": 20264,
                "period_end_date": pd.Timestamp("2026-12-31"),
                "total_assets_bn": max(preds["total_assets_bn"], float(last["total_assets_bn"])),
                "cash_and_cbrt_bn": round(float(last["cash_and_cbrt_bn"]) * 1.04, 2),
                "total_loans_bn": max(preds["total_loans_bn"], float(last["total_loans_bn"])),
                "total_deposits_bn": max(preds["total_deposits_bn"], float(last["total_deposits_bn"])),
                "total_equity_bn": max(preds["total_equity_bn"], float(last["total_equity_bn"])),
                "q_interest_income_bn": round(float(last["q_interest_income_bn"]) * 1.03, 2),
                "q_interest_expense_bn": round(float(last["q_interest_expense_bn"]) * 1.01, 2),
                "q_nii_bn": preds["q_nii_bn"],
                "q_swap_adj_nii_bn": preds["q_swap_adj_nii_bn"],
                "q_net_fee_bn": max(preds["q_net_fee_bn"], 0.5),
                "q_swap_cost_bn": round(preds["q_swap_adj_nii_bn"] - preds["q_nii_bn"], 2),
                "q_operating_income_bn": round(float(last["q_operating_income_bn"]) * 1.04, 2),
                "q_provisions_bn": max(preds["q_provisions_bn"], 0.5),
                "q_opex_bn": max(preds["q_opex_bn"], 1.0),
                "q_net_profit_bn": preds["q_net_profit_bn"],
                "roe_annualized_pct": round(400.0 * preds["q_net_profit_bn"] / max(avg_eq, 1.0), 2),
                "roa_annualized_pct": round(400.0 * preds["q_net_profit_bn"] / max(avg_as, 1.0), 2),
                "nim_annualized_pct": round(400.0 * preds["q_nii_bn"] / max(avg_as, 1.0), 2),
                "swap_adj_nim_pct": round(400.0 * preds["q_swap_adj_nii_bn"] / max(avg_as, 1.0), 2),
                "loan_to_deposit_pct": round(
                    100.0 * max(preds["total_loans_bn"], 1.0) / max(preds["total_deposits_bn"], 1.0), 2
                ),
                "fee_to_opex_coverage_pct": round(
                    100.0 * max(preds["q_net_fee_bn"], 0.5) / max(preds["q_opex_bn"], 1.0), 2
                ),
                "cost_to_income_pct": round(
                    100.0 * max(preds["q_opex_bn"], 1.0) / max(float(last["q_operating_income_bn"]) * 1.04, 1.0),
                    2,
                ),
                "cost_of_risk_bps": round(
                    40000.0 * max(preds["q_provisions_bn"], 0.5) / max(preds["total_loans_bn"], 1.0), 0
                ),
                "asset_market_share_pct": float(last["asset_market_share_pct"]),
                "loan_market_share_pct": float(last["loan_market_share_pct"]),
                "deposit_market_share_pct": float(last["deposit_market_share_pct"]),
                "loan_growth_yoy_pct": float(last["loan_growth_yoy_pct"]),
                "record_type": "AI Tahmin (2026-Q4E)",
                "cor_zscore": 0.0,
                "roe_zscore": 0.0,
                "risk_signal": "Model Öngörüsü",
            }
        )

    df_fc = pd.DataFrame(forecast_rows)
    tot_fc_assets = df_fc["total_assets_bn"].sum()
    tot_fc_loans = df_fc["total_loans_bn"].sum()
    tot_fc_deps = df_fc["total_deposits_bn"].sum()
    df_fc["asset_market_share_pct"] = (100.0 * df_fc["total_assets_bn"] / tot_fc_assets).round(2)
    df_fc["loan_market_share_pct"] = (100.0 * df_fc["total_loans_bn"] / tot_fc_loans).round(2)
    df_fc["deposit_market_share_pct"] = (100.0 * df_fc["total_deposits_bn"] / tot_fc_deps).round(2)

    combined = pd.concat([df, df_fc], ignore_index=True)
    combined["period_end_date"] = pd.to_datetime(combined["period_end_date"])
    return combined.sort_values(["period_sort_key", "bank_code"]).reset_index(drop=True)


def build_product() -> None:
    con = duckdb.connect(str(DB_PATH))
    df_kpis = con.execute("SELECT * FROM fct_bank_quarterly_kpis").df()
    df_dim_bank = con.execute("SELECT * FROM dim_bank").df()
    df_dim_period = con.execute("SELECT * FROM dim_period").df()

    df_master = generate_forecasts_and_anomalies(df_kpis)
    con.register("df_master_view", df_master)
    con.execute("CREATE OR REPLACE TABLE fct_bank_tableau_mart AS SELECT * FROM df_master_view;")
    con.close()

    # Print real 2026-Q3 snapshot summary for verification & story grounding
    q3_26 = df_master[df_master["period_code"] == "2026-Q3"].sort_values("q_net_profit_bn", ascending=False)
    print("\n=== 2026-Q3 GERÇEK KAP BANKACILIK ÖZETİ ===")
    print(
        q3_26[
            [
                "bank_code",
                "total_assets_bn",
                "q_net_profit_bn",
                "roe_annualized_pct",
                "loan_to_deposit_pct",
                "fee_to_opex_coverage_pct",
                "cost_of_risk_bps",
            ]
        ].to_string(index=False)
    )

    captions = {
        "bank_code": "Borsa Kodu",
        "bank_name": "Banka Adı",
        "ownership_group": "Sermaye Grubu",
        "fiscal_year": "Mali Yıl",
        "fiscal_quarter": "Çeyrek",
        "period_code": "Dönem",
        "period_end_date": "Dönem Sonu Tarihi",
        "record_type": "Veri Tipi",
        "risk_signal": "Analitik Risk Sinyali",
        "total_assets_bn": "Toplam Aktifler (Milyar TL)",
        "total_loans_bn": "Toplam Krediler (Milyar TL)",
        "total_deposits_bn": "Toplam Mevduat (Milyar TL)",
        "total_equity_bn": "Özkaynaklar (Milyar TL)",
        "q_nii_bn": "Çeyreklik Net Faiz Geliri (Milyar TL)",
        "q_swap_adj_nii_bn": "Swap Düzeltilmiş Net Faiz Geliri (Milyar TL)",
        "q_net_fee_bn": "Çeyreklik Net Ücret ve Komisyon (Milyar TL)",
        "q_provisions_bn": "Çeyreklik Beklenen Zarar Karşılığı (Milyar TL)",
        "q_opex_bn": "Çeyreklik Faaliyet Gideri OPEX (Milyar TL)",
        "q_net_profit_bn": "Çeyreklik Net Dönem Kârı (Milyar TL)",
        "roe_annualized_pct": "Yıllıklandırılmış Özkaynak Kârlılığı ROE (%)",
        "roa_annualized_pct": "Yıllıklandırılmış Aktif Kârlılığı ROA (%)",
        "nim_annualized_pct": "Net Faiz Marjı NIM (%)",
        "swap_adj_nim_pct": "Swap Düzeltilmiş NIM (%)",
        "loan_to_deposit_pct": "Kredi / Mevduat Oranı (%)",
        "fee_to_opex_coverage_pct": "Komisyon / OPEX Karşılama Oranı (%)",
        "cost_to_income_pct": "Gider / Gelir Oranı (%)",
        "cost_of_risk_bps": "Kredi Risk Maliyeti - Cost of Risk (bps)",
        "asset_market_share_pct": "6 Büyük Banka Aktif Payı (%)",
    }

    parameters = [
        ParameterSpec(
            internal_name="[Parameter 1]",
            caption="Fonlama Faiz Şoku (bps)",
            datatype="real",
            value=100.0,
            min_val=-300.0,
            max_val=500.0,
            step=25.0,
        ),
        ParameterSpec(
            internal_name="[Parameter 2]",
            caption="Kredi Karşılık Artış Şoku (%)",
            datatype="real",
            value=20.0,
            min_val=0.0,
            max_val=100.0,
            step=5.0,
        ),
    ]

    calc_fields = [
        CalcFieldSpec(
            internal_name="[Calc_Stres_Net_Kar]",
            caption="Stres Sonrası Net Kâr (Milyar TL)",
            formula=(
                "SUM([q_net_profit_bn]) "
                "- (SUM([total_deposits_bn]) * ([Parameters].[Parameter 1] / 10000.0) * 0.25 * 0.35) "
                "- (SUM([q_provisions_bn]) * ([Parameters].[Parameter 2] / 100.0) * 0.75)"
            ),
            datatype="real",
            default_format="#,##0.0",
            is_aggregated=True,
        ),
        CalcFieldSpec(
            internal_name="[Calc_Stres_ROE]",
            caption="Stres Sonrası ROE (%)",
            formula="400.0 * [Calc_Stres_Net_Kar] / NULLIF(SUM([total_equity_bn]), 0)",
            datatype="real",
            default_format="#,##0.0",
            is_aggregated=True,
        ),
        CalcFieldSpec(
            internal_name="[Calc_LOD_Aktif_Pay]",
            caption="LOD Aktif Pazar Payı (%)",
            formula="100.0 * SUM([total_assets_bn]) / SUM({FIXED [period_code] : SUM([total_assets_bn])})",
            datatype="real",
            default_format="#,##0.0",
            is_aggregated=True,
        ),
    ]

    avg_cols = [
        "roe_annualized_pct",
        "roa_annualized_pct",
        "nim_annualized_pct",
        "swap_adj_nim_pct",
        "loan_to_deposit_pct",
        "fee_to_opex_coverage_pct",
        "cost_to_income_pct",
        "cost_of_risk_bps",
        "asset_market_share_pct",
        "loan_market_share_pct",
        "deposit_market_share_pct",
        "loan_growth_yoy_pct",
        "cor_zscore",
        "roe_zscore",
    ]

    worksheets = [
        # Hidden helper KPI tiles (only used flush inside dashboard header ribbon — never shown as standalone tabs!)
        WorksheetSpec(
            name="KPI_Toplam_Net_Kar",
            title="Toplam Net Kâr",
            mark="Text",
            text=[FieldRef("q_net_profit_bn", "Sum")],
            ban_subtitle="6 BÜYÜK BANKA NET KÂR (MİLYAR TL)",
            hidden=True,
        ),
        WorksheetSpec(
            name="KPI_Ortalama_ROE",
            title="Ortalama ROE",
            mark="Text",
            text=[FieldRef("roe_annualized_pct", "Avg")],
            ban_subtitle="YILLIKLANDIRILMIŞ ORTALAMA ROE (%)",
            hidden=True,
        ),
        WorksheetSpec(
            name="KPI_Komisyon_OPEX",
            title="Komisyon / OPEX",
            mark="Text",
            text=[FieldRef("fee_to_opex_coverage_pct", "Avg")],
            ban_subtitle="KOMİSYON / OPEX KARŞILAMA (%)",
            hidden=True,
        ),
        WorksheetSpec(
            name="KPI_Stres_Sonrasi_Kar",
            title="Stres Sonrası Kâr",
            mark="Text",
            text=[FieldRef("[Calc_Stres_Net_Kar]", "User")],
            ban_subtitle="STRES SONRASI NET KÂR (MİLYAR TL)",
            hidden=True,
        ),
        # Visible Multi-Metric Analytical Report Pages
        WorksheetSpec(
            name="Rapor 1 - Banka Olcek ve Karlilik Karnesi",
            title="Banka Bilanço Ölçeği, Net Kâr, ROE (%) ve Komisyon/OPEX Karşılama Karnesi",
            mark="Bar",
            rows=[FieldRef("ownership_group", "None"), FieldRef("bank_name", "None")],
            rows_op="/",
            cols=[
                FieldRef("total_assets_bn", "Avg"),
                FieldRef("q_net_profit_bn", "Sum"),
                FieldRef("roe_annualized_pct", "Avg"),
                FieldRef("fee_to_opex_coverage_pct", "Avg"),
            ],
            cols_op="+",
            color=FieldRef("ownership_group", "None"),
            tooltip=[FieldRef("[Calc_LOD_Aktif_Pay]", "User"), FieldRef("loan_to_deposit_pct", "Avg")],
            sort_dim=FieldRef("bank_name", "None"),
            sort_by=FieldRef("q_net_profit_bn", "Sum"),
            sort_shelf="rows",
            sort_dir="DESC",
        ),
        WorksheetSpec(
            name="Rapor 2 - Ceyreklik Kar ve Marj Dongusu",
            title="Çeyreklik Net Kâr, Swap Düzeltilmiş NIM (%) ve ROE (%) Döngüsü (2023-Q1 – 2026-Q4E)",
            mark="Line",
            rows=[
                FieldRef("q_net_profit_bn", "Sum"),
                FieldRef("swap_adj_nim_pct", "Avg"),
                FieldRef("roe_annualized_pct", "Avg"),
            ],
            rows_op="+",
            cols=[FieldRef("period_code", "None")],
            color=FieldRef("bank_name", "None"),
            tooltip=[FieldRef("record_type", "None"), FieldRef("cost_of_risk_bps", "Avg")],
            show_labels=False,
        ),
        WorksheetSpec(
            name="Rapor 3 - Kredi Risk ve Karsilik Matrisi",
            title="Sermaye Grubu ve Banka Bazında Dönemsel Kredi Risk Maliyeti (Cost of Risk - bps) Matrisi",
            mark="Square",
            rows=[FieldRef("ownership_group", "None"), FieldRef("bank_name", "None")],
            rows_op="/",
            cols=[FieldRef("period_code", "None")],
            color=FieldRef("cost_of_risk_bps", "Avg"),
            text=[FieldRef("cost_of_risk_bps", "Avg")],
            tooltip=[FieldRef("risk_signal", "None"), FieldRef("q_provisions_bn", "Sum")],
        ),
        WorksheetSpec(
            name="Rapor 4 - Likidite ve Komisyon Konumlandirma",
            title="Kredi/Mevduat Dengesi (%) vs Komisyonların OPEX'i Karşılama Gücü (%) Stratejik Haritası",
            mark="Circle",
            rows=[FieldRef("fee_to_opex_coverage_pct", "Avg")],
            cols=[FieldRef("loan_to_deposit_pct", "Avg")],
            color=FieldRef("ownership_group", "None"),
            size=FieldRef("total_assets_bn", "Avg"),
            text=[FieldRef("bank_name", "None")],
            detail=[FieldRef("bank_name", "None")],
            tooltip=[FieldRef("roe_annualized_pct", "Avg"), FieldRef("q_net_profit_bn", "Sum")],
        ),
        WorksheetSpec(
            name="Rapor 5 - Stres Senaryo Karsilastirmasi",
            title="Faiz ve Karşılık Şoku Altında Baz Net Kâr, Stres Sonrası Net Kâr ve Stres ROE (%) Karşılaştırması",
            mark="Bar",
            rows=[FieldRef("ownership_group", "None"), FieldRef("bank_name", "None")],
            rows_op="/",
            cols=[
                FieldRef("q_net_profit_bn", "Sum"),
                FieldRef("[Calc_Stres_Net_Kar]", "User"),
                FieldRef("[Calc_Stres_ROE]", "User"),
            ],
            cols_op="+",
            color=FieldRef("[Calc_Stres_ROE]", "User"),
            sort_dim=FieldRef("bank_name", "None"),
            sort_by=FieldRef("q_net_profit_bn", "Sum"),
            sort_shelf="rows",
            sort_dir="DESC",
        ),
    ]

    dashboards = [
        DashboardSpec(
            name="1. Bankacilik Yonetici Komuta Paneli",
            auto_size=True,
            zones=[
                ZoneSpec(
                    zone_type="text",
                    x=0,
                    y=0,
                    w=100000,
                    h=7200,
                    text_title="TÜRK BANKACILIK PERFORMANS VE KÂRLILIK KOMUTA MERKEZİ (KAP / UFRS 2023-Q1 – 2026-Q4E)",
                    text_subtitle="GARAN · AKBNK · ISCTR · YKBNK · VAKBN · HALKB | Tekil Çeyreklik Kârlılık, Swap Düzeltilmiş Marj, Komisyon/OPEX Tamponu ve Risk Maliyeti",
                    bg_color="#0F2C59",
                    border_color="#0F2C59",
                ),
                ZoneSpec(zone_type="worksheet", name="KPI_Toplam_Net_Kar", x=0, y=7200, w=25000, h=9800, show_title=False, bg_color="#F8FAFC"),
                ZoneSpec(zone_type="worksheet", name="KPI_Ortalama_ROE", x=25000, y=7200, w=25000, h=9800, show_title=False, bg_color="#F8FAFC"),
                ZoneSpec(zone_type="worksheet", name="KPI_Komisyon_OPEX", x=50000, y=7200, w=25000, h=9800, show_title=False, bg_color="#F8FAFC"),
                ZoneSpec(zone_type="worksheet", name="KPI_Stres_Sonrasi_Kar", x=75000, y=7200, w=25000, h=9800, show_title=False, bg_color="#F8FAFC"),
                ZoneSpec(zone_type="worksheet", name="Rapor 1 - Banka Olcek ve Karlilik Karnesi", x=0, y=17000, w=52000, h=42000),
                ZoneSpec(zone_type="worksheet", name="Rapor 2 - Ceyreklik Kar ve Marj Dongusu", x=52000, y=17000, w=48000, h=42000),
                ZoneSpec(zone_type="worksheet", name="Rapor 4 - Likidite ve Komisyon Konumlandirma", x=0, y=59000, w=44000, h=41000),
                ZoneSpec(zone_type="worksheet", name="Rapor 3 - Kredi Risk ve Karsilik Matrisi", x=44000, y=59000, w=56000, h=41000),
            ],
        ),
        DashboardSpec(
            name="2. Faiz ve Karsilik Stres Simulatoru",
            auto_size=True,
            zones=[
                ZoneSpec(
                    zone_type="text",
                    x=0,
                    y=0,
                    w=100000,
                    h=7200,
                    text_title="KARAR MEKANİZMASI: FONLAMA FAİZİ VE KREDİ KARŞILIK STRES SİMÜLATÖRÜ",
                    text_subtitle="Sağdaki parametre sürgüleriyle mevduat yeniden fiyatlama şokunun (bps) ve beklenen zarar karşılığı artışının (%) banka kârlarına etkisini canlı test edin",
                    bg_color="#0F2C59",
                    border_color="#0F2C59",
                ),
                ZoneSpec(zone_type="worksheet", name="Rapor 5 - Stres Senaryo Karsilastirmasi", x=0, y=7200, w=76000, h=49000),
                ZoneSpec(zone_type="worksheet", name="Rapor 3 - Kredi Risk ve Karsilik Matrisi", x=0, y=56200, w=76000, h=43800),
                ZoneSpec(
                    zone_type="paramctrl",
                    param_internal_name="[Parameter 1]",
                    text_title="1. Fonlama Faiz Şoku (bps)",
                    x=76000,
                    y=7200,
                    w=24000,
                    h=12500,
                    bg_color="#F8FAFC",
                ),
                ZoneSpec(
                    zone_type="paramctrl",
                    param_internal_name="[Parameter 2]",
                    text_title="2. Kredi Karşılık Şoku (%)",
                    x=76000,
                    y=19700,
                    w=24000,
                    h=12500,
                    bg_color="#F8FAFC",
                ),
                ZoneSpec(
                    zone_type="worksheet",
                    name="KPI_Stres_Sonrasi_Kar",
                    x=76000,
                    y=32200,
                    w=24000,
                    h=13000,
                    show_title=False,
                    bg_color="#F8FAFC",
                ),
                ZoneSpec(
                    zone_type="color",
                    name="Rapor 5 - Stres Senaryo Karsilastirmasi",
                    color_field=FieldRef("[Calc_Stres_ROE]", "User"),
                    x=76000,
                    y=45200,
                    w=24000,
                    h=11000,
                    bg_color="#FFFFFF",
                ),
                ZoneSpec(
                    zone_type="text",
                    x=76000,
                    y=56200,
                    w=24000,
                    h=43800,
                    text_title="Karar Kuralları ve Lejant Notu",
                    text_subtitle=(
                        "• Kısa vadeli TL mevduat yenileme hızı kredi vadesinden kısa olduğu için +100 bps fonlama şoku ilk çeyrekte net faiz gelirini baskılar.\n"
                        "• Komisyon/OPEX karşılama oranı %100'ün üzerinde olan özel bankalar (GARAN %152, AKBNK %147) faiz marjı daralmasını komisyon gelirleriyle tamponlar.\n"
                        "• Cost of Risk > 300 bps hücreleri ihtiyatlı karşılık ayrımını ve yakın izleme geçişlerini işaret eder."
                    ),
                    bg_color="#F1F5F9",
                ),
            ],
        ),
    ]

    story = StorySpec(
        name="3. Yonetici Sunum Hikayesi",
        title="Türk Bankacılık Sektörü: Özel vs Kamu Kârlılık Dinamikleri ve Stres Dayanıklılığı",
        points=[
            StoryPointSpec(
                caption="1. Yönetici Özeti: 6 Büyük Bankanın Aktif Ölçeği, Çeyreklik Net Kârı ve ROE Dengesi",
                captured_sheet="1. Bankacilik Yonetici Komuta Paneli",
            ),
            StoryPointSpec(
                caption="2. Çok Boyutlu Karne: Aktif Büyüklüğü, Net Kâr, ROE ve Komisyon/OPEX Karşılama Gücü Yan Yana",
                captured_sheet="Rapor 1 - Banka Olcek ve Karlilik Karnesi",
            ),
            StoryPointSpec(
                caption="3. Para Politikası Geçişkenliği: Net Kâr, Swap Düzeltilmiş NIM ve ROE Döngüsü (2023-Q1 – 2026-Q4E)",
                captured_sheet="Rapor 2 - Ceyreklik Kar ve Marj Dongusu",
            ),
            StoryPointSpec(
                caption="4. Kredi Kalitesi İzleme: Dönemsel Kredi Risk Maliyeti (Cost of Risk - bps) Yoğunluk Matrisi",
                captured_sheet="Rapor 3 - Kredi Risk ve Karsilik Matrisi",
            ),
            StoryPointSpec(
                caption="5. Karar Mekanizması: Fonlama Faizi ve Karşılık Şoku Altında Banka Kâr Dayanıklılık Simülasyonu",
                captured_sheet="2. Faiz ve Karsilik Stres Simulatoru",
            ),
        ],
    )

    data_dict = [
        {"table": "fct_bank_tableau_mart", "column": "period_code", "description": "Mali dönem kodu (2023-Q1 .. 2026-Q3 gerçekleşen KAP, 2026-Q4E Huber regresyon tahmini)", "unit": "YYYY-QN"},
        {"table": "fct_bank_tableau_mart", "column": "q_net_profit_bn", "description": "KAP kümülatif gelir tablosundan ayrıştırılmış tekil çeyreklik net dönem kârı", "unit": "Milyar TL"},
        {"table": "fct_bank_tableau_mart", "column": "q_swap_adj_nii_bn", "description": "Çeyreklik Net Faiz Geliri + Türev/Swap İşlemleri Kâr/Zararı (3C + 3CCB)", "unit": "Milyar TL"},
        {"table": "fct_bank_tableau_mart", "column": "roe_annualized_pct", "description": "4 * Çeyreklik Net Kâr / Ortalama Özkaynaklar", "unit": "%"},
        {"table": "fct_bank_tableau_mart", "column": "fee_to_opex_coverage_pct", "description": "Çeyreklik Net Ücret ve Komisyon Gelirlerinin Faaliyet Giderlerini (OPEX) karşılama oranı", "unit": "%"},
        {"table": "fct_bank_tableau_mart", "column": "cost_of_risk_bps", "description": "Yıllıklandırılmış Beklenen Zarar Karşılık Gideri / Toplam Krediler", "unit": "Baz Puan (bps)"},
        {"table": "Tableau Hesaplanan Alan", "column": "[Calc_Stres_Net_Kar]", "description": "Fonlama Faiz Şoku (bps) ve Kredi Karşılık Artış Şoku (%) parametrelerine bağlı stres sonrası net kâr", "unit": "Milyar TL"},
    ]

    paths = compile_tableau_product(
        project_slug="turk_bankacilik_performans",
        project_caption="Türk Bankacılık KAP UFRS Analitik Veri",
        main_df=df_master,
        star_sheets={
            "dim_bank": df_dim_bank,
            "dim_period": df_dim_period,
            "fct_bank_quarterly_kpis": df_kpis,
        },
        data_dictionary=data_dict,
        column_captions=captions,
        parameters=parameters,
        calc_fields=calc_fields,
        worksheets=worksheets,
        dashboards=dashboards,
        story=story,
        output_tableau_dir=TABLEAU_DIR,
        output_exports_dir=EXPORTS_DIR,
        avg_measures=avg_cols,
    )

    stats = verify_tableau_product(paths["twbx"], expected_min_rows=90)
    print("[VERIFIED BANKING TABLEAU PRODUCT]", stats)
    for k, v in paths.items():
        print(f"  -> {k}: {v}")


if __name__ == "__main__":
    build_product()
