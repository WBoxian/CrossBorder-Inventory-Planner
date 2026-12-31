-- The two annual tabs overlap on 2010-12-01 through 2010-12-09.
-- Retain the higher multiplicity of a line across tabs. Do not "DISTINCT"
-- legitimate repeated lines within one invoice. Do not use customer identifiers.
CREATE TEMP TABLE tagged AS
WITH matching AS (
    SELECT *, row_number() OVER (
        PARTITION BY source_sheet, invoice, sku, sold_at, price, units, market
    ) AS copy_no
    FROM invoice_lines
    WHERE sold_at >= DATE '2010-12-01' AND sold_at < DATE '2010-12-10'
),
duplicates AS (
    SELECT *, row_number() OVER (
        PARTITION BY invoice, sku, sold_at, price, units, market, copy_no
        ORDER BY source_sheet
    ) > 1 AS repeated
    FROM matching
),
all_lines AS (
    SELECT * EXCLUDE (copy_no) FROM duplicates
    UNION ALL
    SELECT *, false FROM invoice_lines
    WHERE sold_at IS NULL OR sold_at < DATE '2010-12-01' OR sold_at >= DATE '2010-12-10'
)
SELECT *, CASE
    WHEN repeated THEN 'sheet_overlap'
    WHEN sold_at IS NULL OR sold_at < DATE '2009-12-07' OR sold_at >= DATE '2011-12-05' THEN 'edge_days'
    WHEN NOT regexp_full_match(invoice, '[0-9]+') OR units IS NULL OR units <= 0 THEN 'credit_or_adjustment'
    WHEN price IS NULL OR price <= 0 OR NOT regexp_full_match(sku, '[0-9]{5}[a-zA-Z]*') THEN 'non_product'
    WHEN market IN ('United Kingdom','Unspecified','European Community','', 'Channel Islands') OR market IS NULL THEN 'out_of_scope'
    ELSE 'kept' END AS disposition
FROM all_lines;
