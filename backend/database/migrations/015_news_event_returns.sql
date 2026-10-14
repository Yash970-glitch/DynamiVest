-- Event-study results: abnormal returns around each news story per company.
CREATE TABLE IF NOT EXISTS news_event_returns (
    news_id      BIGINT NOT NULL REFERENCES news_items(news_id) ON DELETE CASCADE,
    company_id   INTEGER NOT NULL REFERENCES companies(company_id) ON DELETE CASCADE,
    event_day    DATE NOT NULL,
    benchmark    VARCHAR(20) NOT NULL,
    beta         NUMERIC(8,4),
    sigma        NUMERIC(10,6),
    car_pre_5    NUMERIC(10,6),
    car_0        NUMERIC(10,6),
    car_0_1      NUMERIC(10,6),
    car_0_5      NUMERIC(10,6),
    car_0_20     NUMERIC(10,6),
    computed_at  TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (news_id, company_id)
);
CREATE INDEX IF NOT EXISTS idx_news_event_returns_company ON news_event_returns (company_id, event_day);
