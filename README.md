# 🏗️ IPL Data Warehouse & SQL Analytics Pipeline

An end-to-end ETL pipeline that ingests raw IPL match and ball-by-ball data (2008–2024, 1,095 matches / 260,920 deliveries), cleans and standardizes it, and loads it into a **star-schema data warehouse**. Includes a library of advanced SQL analytics queries answering real cricket-analytics business questions.

> This mirrors the same pattern used in production at scale (Snowflake/Redshift) — here built on SQLite so anyone can clone and run it with zero infrastructure setup.

## Why this project

Built to demonstrate the exact skills used in my day job at Quanta Computer and Capital One: designing ETL pipelines, enforcing data quality, modeling star schemas, and writing production-grade SQL (CTEs, window functions, ranking) to answer business questions.

## Architecture

```
Raw CSVs (matches.csv, deliveries.csv)
        │
        ▼
 EXTRACT  →  pandas.read_csv()
        │
        ▼
 TRANSFORM
   • standardize renamed franchises (e.g. Delhi Daredevils → Delhi Capitals)
   • parse multi-year season labels, fix nulls, dedupe
   • derive match phase (powerplay / middle / death), dot-balls, boundaries
        │
        ▼
 LOAD  →  SQLite star schema
   dim_teams · dim_players · dim_venues · dim_date
   fact_matches · fact_deliveries
        │
        ▼
 DATA QUALITY CHECKS  →  row counts, null checks, orphan-key checks
        │
        ▼
 SQL ANALYTICS LAYER  →  12 business-question queries (sql/analytics_queries.sql)
```

## Tech stack
Python (Pandas, NumPy) · SQLite · SQL (CTEs, window functions) · Matplotlib

## Project structure
```
01-etl-sql-pipeline/
├── data/                       raw source CSVs
├── scripts/
│   ├── etl_pipeline.py         extract → transform → load
│   └── run_analytics.py        runs SQL queries, renders chart screenshots
├── sql/
│   └── analytics_queries.sql   12 annotated analytical queries
├── screenshots/                chart outputs (see below)
├── ipl_warehouse.db            generated SQLite warehouse (gitignored if large)
└── README.md
```

## How to run
```bash
pip install pandas numpy matplotlib
python scripts/etl_pipeline.py     # builds ipl_warehouse.db
python scripts/run_analytics.py    # runs SQL, generates charts in /screenshots
```

## Sample insights surfaced

| Question | Answer |
|---|---|
| Which team has the best win % (min. 20 matches)? | Gujarat Titans — 62.2% |
| Does winning the toss actually help you win? | See `screenshots/02_toss_impact.png` — the edge is real but modest |
| Which phase of the innings is riskiest for bowlers? | Death overs (16–20): highest runs/ball, lowest dot-ball % |
| Who were the most economical bowlers of all time (60+ wkts)? | See `screenshots/05_best_economy_bowlers.png` |

## Screenshots

**Team win percentage across 17 seasons**
`screenshots/01_team_win_pct.png`

**Toss impact on match outcome**
`screenshots/02_toss_impact.png`

**Powerplay vs Middle vs Death overs scoring**
`screenshots/03_phase_analysis.png`

**Orange Cap winner by season**
`screenshots/04_orange_cap_by_season.png`

**Most economical bowlers**
`screenshots/05_best_economy_bowlers.png`

## Data quality checks implemented
- Row-count validation after each load stage
- Null-value audits on critical fields (winner, result_margin)
- Orphan foreign-key check (deliveries referencing non-existent matches)
- Duplicate primary-key detection on `match_id`

## Data source
Ball-by-ball and match-level data for IPL 2008–2024, originally sourced from [Cricsheet.org](https://cricsheet.org) and redistributed via public GitHub datasets.
