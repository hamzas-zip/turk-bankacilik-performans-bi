WITH pivoted AS (
    SELECT
        s.ticker AS bank_code,
        b.bank_name,
        b.ownership_group,
        s.fiscal_year,
        s.fiscal_quarter,
        s.period_code,
        s.period_sort_key,
        s.period_end_date,
        -- Point-in-time Balance Sheet (Milyar TL)
        MAX(CASE WHEN s.item_code = '1Z' THEN s.amount_billion_try END) AS total_assets_bn,
        MAX(CASE WHEN s.item_code = '1A' THEN s.amount_billion_try END) AS cash_and_cbrt_bn,
        MAX(CASE WHEN s.item_code = '1AF' THEN s.amount_billion_try END) AS total_loans_bn,
        MAX(CASE WHEN s.item_code = '2A' THEN s.amount_billion_try END) AS total_deposits_bn,
        MAX(CASE WHEN s.item_code = '2O' THEN s.amount_billion_try END) AS total_equity_bn,
        -- Cumulative YTD Income Statement (Milyar TL)
        MAX(CASE WHEN s.item_code = '3A' THEN s.amount_billion_try END) AS ytd_interest_income_bn,
        MAX(CASE WHEN s.item_code = '3B' THEN s.amount_billion_try END) AS ytd_interest_expense_bn,
        MAX(CASE WHEN s.item_code = '3C' THEN s.amount_billion_try END) AS ytd_net_interest_income_bn,
        MAX(CASE WHEN s.item_code = '3CA' THEN s.amount_billion_try END) AS ytd_net_fee_income_bn,
        MAX(CASE WHEN s.item_code = '3CC' THEN s.amount_billion_try END) AS ytd_trading_swap_pnl_bn,
        MAX(CASE WHEN s.item_code = '3CCB' THEN s.amount_billion_try END) AS ytd_derivative_swap_pnl_bn,
        MAX(CASE WHEN s.item_code = '3CE' THEN s.amount_billion_try END) AS ytd_operating_income_bn,
        MAX(CASE WHEN s.item_code = '3CF' THEN s.amount_billion_try END) AS ytd_credit_provisions_bn,
        MAX(CASE WHEN s.item_code = '3CG' THEN s.amount_billion_try END) AS ytd_opex_bn,
        MAX(CASE WHEN s.item_code = '3Z' THEN s.amount_billion_try END) AS ytd_net_profit_bn
    FROM {{ ref('stg_kap_ufrs') }} s
    INNER JOIN {{ ref('dim_bank') }} b
        ON s.ticker = b.bank_code
    GROUP BY 1, 2, 3, 4, 5, 6, 7, 8
),
quarterly_decum AS (
    SELECT
        p.*,
        LAG(total_equity_bn) OVER (PARTITION BY bank_code ORDER BY period_sort_key) AS prev_equity_bn,
        LAG(total_assets_bn) OVER (PARTITION BY bank_code ORDER BY period_sort_key) AS prev_assets_bn,
        LAG(total_loans_bn, 4) OVER (PARTITION BY bank_code ORDER BY period_sort_key) AS yoy_loans_bn,
        CASE
            WHEN fiscal_quarter = 1 THEN ytd_interest_income_bn
            ELSE ytd_interest_income_bn - LAG(ytd_interest_income_bn) OVER (PARTITION BY bank_code, fiscal_year ORDER BY fiscal_quarter)
        END AS q_interest_income_bn,
        CASE
            WHEN fiscal_quarter = 1 THEN ytd_interest_expense_bn
            ELSE ytd_interest_expense_bn - LAG(ytd_interest_expense_bn) OVER (PARTITION BY bank_code, fiscal_year ORDER BY fiscal_quarter)
        END AS q_interest_expense_bn,
        CASE
            WHEN fiscal_quarter = 1 THEN ytd_net_interest_income_bn
            ELSE ytd_net_interest_income_bn - LAG(ytd_net_interest_income_bn) OVER (PARTITION BY bank_code, fiscal_year ORDER BY fiscal_quarter)
        END AS q_nii_bn,
        CASE
            WHEN fiscal_quarter = 1 THEN ytd_net_fee_income_bn
            ELSE ytd_net_fee_income_bn - LAG(ytd_net_fee_income_bn) OVER (PARTITION BY bank_code, fiscal_year ORDER BY fiscal_quarter)
        END AS q_net_fee_bn,
        CASE
            WHEN fiscal_quarter = 1 THEN COALESCE(ytd_derivative_swap_pnl_bn, ytd_trading_swap_pnl_bn, 0)
            ELSE COALESCE(ytd_derivative_swap_pnl_bn, ytd_trading_swap_pnl_bn, 0)
                 - LAG(COALESCE(ytd_derivative_swap_pnl_bn, ytd_trading_swap_pnl_bn, 0)) OVER (PARTITION BY bank_code, fiscal_year ORDER BY fiscal_quarter)
        END AS q_swap_cost_bn,
        CASE
            WHEN fiscal_quarter = 1 THEN ytd_operating_income_bn
            ELSE ytd_operating_income_bn - LAG(ytd_operating_income_bn) OVER (PARTITION BY bank_code, fiscal_year ORDER BY fiscal_quarter)
        END AS q_operating_income_bn,
        CASE
            WHEN fiscal_quarter = 1 THEN ytd_credit_provisions_bn
            ELSE ytd_credit_provisions_bn - LAG(ytd_credit_provisions_bn) OVER (PARTITION BY bank_code, fiscal_year ORDER BY fiscal_quarter)
        END AS q_provisions_bn,
        CASE
            WHEN fiscal_quarter = 1 THEN ytd_opex_bn
            ELSE ytd_opex_bn - LAG(ytd_opex_bn) OVER (PARTITION BY bank_code, fiscal_year ORDER BY fiscal_quarter)
        END AS q_opex_bn,
        CASE
            WHEN fiscal_quarter = 1 THEN ytd_net_profit_bn
            ELSE ytd_net_profit_bn - LAG(ytd_net_profit_bn) OVER (PARTITION BY bank_code, fiscal_year ORDER BY fiscal_quarter)
        END AS q_net_profit_bn
    FROM pivoted p
),
sector_totals AS (
    SELECT
        period_code,
        SUM(total_assets_bn) AS sector6_assets_bn,
        SUM(total_loans_bn) AS sector6_loans_bn,
        SUM(total_deposits_bn) AS sector6_deposits_bn
    FROM quarterly_decum
    WHERE fiscal_year >= 2023
    GROUP BY 1
)
SELECT
    q.bank_code,
    q.bank_name,
    q.ownership_group,
    q.fiscal_year,
    q.fiscal_quarter,
    q.period_code,
    q.period_sort_key,
    q.period_end_date,
    ROUND(q.total_assets_bn, 2) AS total_assets_bn,
    ROUND(q.cash_and_cbrt_bn, 2) AS cash_and_cbrt_bn,
    ROUND(q.total_loans_bn, 2) AS total_loans_bn,
    ROUND(q.total_deposits_bn, 2) AS total_deposits_bn,
    ROUND(q.total_equity_bn, 2) AS total_equity_bn,
    ROUND(q.q_interest_income_bn, 2) AS q_interest_income_bn,
    ROUND(q.q_interest_expense_bn, 2) AS q_interest_expense_bn,
    ROUND(q.q_nii_bn, 2) AS q_nii_bn,
    ROUND(q.q_nii_bn + q.q_swap_cost_bn, 2) AS q_swap_adj_nii_bn,
    ROUND(q.q_net_fee_bn, 2) AS q_net_fee_bn,
    ROUND(q.q_swap_cost_bn, 2) AS q_swap_cost_bn,
    ROUND(q.q_operating_income_bn, 2) AS q_operating_income_bn,
    ROUND(q.q_provisions_bn, 2) AS q_provisions_bn,
    ROUND(q.q_opex_bn, 2) AS q_opex_bn,
    ROUND(q.q_net_profit_bn, 2) AS q_net_profit_bn,
    -- Core Banking Ratios (%)
    ROUND(400.0 * q.q_net_profit_bn / NULLIF((q.total_equity_bn + COALESCE(q.prev_equity_bn, q.total_equity_bn)) / 2.0, 0), 2) AS roe_annualized_pct,
    ROUND(400.0 * q.q_net_profit_bn / NULLIF((q.total_assets_bn + COALESCE(q.prev_assets_bn, q.total_assets_bn)) / 2.0, 0), 2) AS roa_annualized_pct,
    ROUND(400.0 * q.q_nii_bn / NULLIF((q.total_assets_bn + COALESCE(q.prev_assets_bn, q.total_assets_bn)) / 2.0, 0), 2) AS nim_annualized_pct,
    ROUND(400.0 * (q.q_nii_bn + q.q_swap_cost_bn) / NULLIF((q.total_assets_bn + COALESCE(q.prev_assets_bn, q.total_assets_bn)) / 2.0, 0), 2) AS swap_adj_nim_pct,
    ROUND(100.0 * q.total_loans_bn / NULLIF(q.total_deposits_bn, 0), 2) AS loan_to_deposit_pct,
    ROUND(100.0 * q.q_net_fee_bn / NULLIF(q.q_opex_bn, 0), 2) AS fee_to_opex_coverage_pct,
    ROUND(100.0 * q.q_opex_bn / NULLIF(GREATEST(q.q_operating_income_bn, 1.0), 0), 2) AS cost_to_income_pct,
    ROUND(40000.0 * q.q_provisions_bn / NULLIF(q.total_loans_bn, 0), 0) AS cost_of_risk_bps,
    ROUND(100.0 * q.total_assets_bn / NULLIF(st.sector6_assets_bn, 0), 2) AS asset_market_share_pct,
    ROUND(100.0 * q.total_loans_bn / NULLIF(st.sector6_loans_bn, 0), 2) AS loan_market_share_pct,
    ROUND(100.0 * q.total_deposits_bn / NULLIF(st.sector6_deposits_bn, 0), 2) AS deposit_market_share_pct,
    ROUND(100.0 * (q.total_loans_bn - q.yoy_loans_bn) / NULLIF(q.yoy_loans_bn, 0), 2) AS loan_growth_yoy_pct
FROM quarterly_decum q
INNER JOIN sector_totals st
    ON q.period_code = st.period_code
WHERE q.fiscal_year >= 2023
ORDER BY q.period_sort_key, q.bank_code
