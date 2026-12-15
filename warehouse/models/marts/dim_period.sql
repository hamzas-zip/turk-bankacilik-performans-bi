SELECT DISTINCT
    period_code,
    fiscal_year,
    fiscal_quarter,
    fiscal_month,
    period_sort_key,
    period_end_date
FROM {{ ref('stg_kap_ufrs') }}
WHERE fiscal_year >= 2023
ORDER BY period_sort_key
