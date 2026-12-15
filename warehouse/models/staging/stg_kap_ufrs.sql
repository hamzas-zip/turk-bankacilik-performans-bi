WITH dedup AS (
    SELECT
        ticker,
        fiscal_year,
        fiscal_month,
        period_code,
        CAST(fiscal_month / 3 AS INTEGER) AS fiscal_quarter,
        (fiscal_year * 10 + CAST(fiscal_month / 3 AS INTEGER)) AS period_sort_key,
        item_code,
        MAX(item_desc_tr) AS item_desc_tr,
        MAX(item_desc_en) AS item_desc_en,
        MAX(amount_try) AS amount_try
    FROM raw.kap_ufrs_statements
    WHERE amount_try IS NOT NULL
    GROUP BY 1, 2, 3, 4, 5, 6, 7
)
SELECT
    ticker,
    fiscal_year,
    fiscal_month,
    fiscal_quarter,
    period_code,
    period_sort_key,
    MAKE_DATE(
        fiscal_year,
        fiscal_month,
        CASE WHEN fiscal_month IN (3, 12) THEN 31 ELSE 30 END
    ) AS period_end_date,
    item_code,
    item_desc_tr,
    item_desc_en,
    amount_try,
    amount_try / 1e9 AS amount_billion_try
FROM dedup
