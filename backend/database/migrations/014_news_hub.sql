-- Unified multi-source news store.
--
-- news_items: one row per distinct article/announcement from any source.
--   dedupe_key = hash of the normalised title; cluster_id groups near-duplicate
--   stories (same event reported by several outlets) so they count once.
-- news_item_companies: which companies an item is about, and how we know.
-- news_item_scores: sentiment and event type per item and scoring method, so
--   lexicon and LLM scores can coexist and be compared.

CREATE TABLE IF NOT EXISTS news_items (
    news_id        BIGSERIAL PRIMARY KEY,
    source         VARCHAR(40)  NOT NULL,   -- google_news, economic_times, moneycontrol, nse_announcement, gdelt, marketaux
    source_item_id VARCHAR(200),
    url            TEXT,
    url_canonical  TEXT,
    title          TEXT NOT NULL,
    summary        TEXT,
    publisher      VARCHAR(200),
    language       VARCHAR(20),
    published_at   TIMESTAMPTZ NOT NULL,
    fetched_at     TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    dedupe_key     CHAR(40) NOT NULL,
    cluster_id     BIGINT,
    category       VARCHAR(120),            -- e.g. NSE announcement subject
    raw            JSONB,
    UNIQUE (source, dedupe_key)
);
CREATE INDEX IF NOT EXISTS idx_news_items_published ON news_items (published_at DESC);
CREATE INDEX IF NOT EXISTS idx_news_items_cluster ON news_items (cluster_id);
CREATE INDEX IF NOT EXISTS idx_news_items_url ON news_items (url_canonical);
CREATE INDEX IF NOT EXISTS idx_news_items_dedupe ON news_items (dedupe_key);

CREATE TABLE IF NOT EXISTS news_item_companies (
    news_id      BIGINT NOT NULL REFERENCES news_items(news_id) ON DELETE CASCADE,
    company_id   INTEGER NOT NULL REFERENCES companies(company_id) ON DELETE CASCADE,
    match_method VARCHAR(40) NOT NULL,      -- query, nse_symbol, name_match, marketaux_entity
    confidence   NUMERIC(4,3) NOT NULL DEFAULT 1.0,
    PRIMARY KEY (news_id, company_id)
);
CREATE INDEX IF NOT EXISTS idx_news_item_companies_company ON news_item_companies (company_id);

CREATE TABLE IF NOT EXISTS news_item_scores (
    news_id     BIGINT NOT NULL REFERENCES news_items(news_id) ON DELETE CASCADE,
    method      VARCHAR(40) NOT NULL,       -- lexicon_v1, llm_<model>
    sentiment   NUMERIC(5,4) NOT NULL,      -- -1 .. +1
    label       VARCHAR(20) NOT NULL,       -- positive / negative / neutral
    event_type  VARCHAR(60),
    rationale   TEXT,
    scored_at   TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (news_id, method)
);

CREATE TABLE IF NOT EXISTS news_fetch_log (
    fetch_id    BIGSERIAL PRIMARY KEY,
    source      VARCHAR(40) NOT NULL,
    query       TEXT,
    fetched_at  TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status      VARCHAR(20) NOT NULL,
    items_seen  INTEGER NOT NULL DEFAULT 0,
    items_new   INTEGER NOT NULL DEFAULT 0,
    error       TEXT
);
CREATE INDEX IF NOT EXISTS idx_news_fetch_log ON news_fetch_log (source, query, fetched_at DESC);
