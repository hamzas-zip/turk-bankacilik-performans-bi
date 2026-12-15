SELECT
    ticker AS bank_code,
    bank_name,
    ownership_group,
    scale_tier
FROM raw.bank_metadata
