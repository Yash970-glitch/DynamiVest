-- Price quality layer: corporate-action adjustment factors, suspect ranges and a
-- clean view that analytics read instead of raw price_history.
--
-- price_adjustment_factors: every candle strictly before effective_date is
--   multiplied by factor (prices) and divided by factor (volume). A 1:2 split
--   effective 2025-04-25 is stored as factor 0.5.
-- price_suspect_ranges: candles in [start_date, end_date] are excluded, e.g. a
--   segment that belongs to a different security after a symbol mix-up.

CREATE TABLE IF NOT EXISTS price_adjustment_factors (
    adjustment_id   BIGSERIAL PRIMARY KEY,
    company_id      INTEGER NOT NULL REFERENCES companies(company_id) ON DELETE CASCADE,
    effective_date  DATE NOT NULL,
    factor          NUMERIC(18,10) NOT NULL CHECK (factor > 0),
    reason          VARCHAR(200) NOT NULL,
    source          VARCHAR(50) NOT NULL,
    observed_ratio  NUMERIC(18,10),
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (company_id, effective_date)
);

CREATE TABLE IF NOT EXISTS price_suspect_ranges (
    suspect_id      BIGSERIAL PRIMARY KEY,
    company_id      INTEGER NOT NULL REFERENCES companies(company_id) ON DELETE CASCADE,
    start_date      DATE NOT NULL,
    end_date        DATE NOT NULL,
    reason          VARCHAR(300) NOT NULL,
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (company_id, start_date, end_date)
);

CREATE OR REPLACE VIEW price_history_clean AS
SELECT
    p.price_id,
    p.company_id,
    p.provider_id,
    p.timeframe,
    p.candle_datetime,
    (p.open_price  * COALESCE(f.cum_factor, 1))::NUMERIC(14,4) AS open_price,
    (p.high_price  * COALESCE(f.cum_factor, 1))::NUMERIC(14,4) AS high_price,
    (p.low_price   * COALESCE(f.cum_factor, 1))::NUMERIC(14,4) AS low_price,
    (p.close_price * COALESCE(f.cum_factor, 1))::NUMERIC(14,4) AS close_price,
    (p.close_price * COALESCE(f.cum_factor, 1))::NUMERIC(14,4) AS adjusted_close,
    p.close_price AS raw_close_price,
    CASE WHEN p.volume IS NULL THEN NULL
         ELSE ROUND(p.volume / COALESCE(f.cum_factor, 1))::BIGINT END AS volume,
    COALESCE(f.cum_factor, 1) AS adjustment_factor
FROM price_history p
LEFT JOIN LATERAL (
    SELECT EXP(SUM(LN(a.factor))) AS cum_factor
    FROM price_adjustment_factors a
    WHERE a.company_id = p.company_id
      AND (p.candle_datetime AT TIME ZONE 'Asia/Kolkata')::date < a.effective_date
) f ON TRUE
WHERE NOT EXISTS (
    SELECT 1 FROM price_suspect_ranges s
    WHERE s.company_id = p.company_id
      AND (p.candle_datetime AT TIME ZONE 'Asia/Kolkata')::date BETWEEN s.start_date AND s.end_date
);
