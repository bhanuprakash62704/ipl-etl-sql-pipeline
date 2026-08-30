"""
IPL Data Warehouse ETL Pipeline
================================
Extracts raw IPL match & ball-by-ball CSVs, cleans and standardizes them,
transforms into a star schema, and loads into a SQLite warehouse
(swap-in replacement for Snowflake/Postgres in this demo).

Author: Bhanu
Run:    python scripts/etl_pipeline.py
"""
import pandas as pd
import numpy as np
import sqlite3
import os
import logging
import time

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("ipl_etl")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(BASE_DIR, "ipl_warehouse.db")

# Standardize franchise renames over the years -> current identity
TEAM_NAME_MAP = {
    "Delhi Daredevils": "Delhi Capitals",
    "Deccan Chargers": "Sunrisers Hyderabad",
    "Kings XI Punjab": "Punjab Kings",
    "Rising Pune Supergiant": "Rising Pune Supergiants",
    "Pune Warriors": "Pune Warriors India",
}


def extract():
    log.info("EXTRACT: reading raw CSV files")
    matches = pd.read_csv(os.path.join(DATA_DIR, "matches.csv"))
    deliveries = pd.read_csv(os.path.join(DATA_DIR, "deliveries.csv"))
    log.info(f"  matches: {matches.shape[0]:,} rows | deliveries: {deliveries.shape[0]:,} rows")
    return matches, deliveries


def clean_matches(matches: pd.DataFrame) -> pd.DataFrame:
    log.info("TRANSFORM: cleaning matches table")
    m = matches.copy()

    # Standardize season to a single calendar year using actual match dates
    # (the raw 'season' label is misleading for multi-year strings, e.g. the
    # matches labeled '2007/08' were all actually played in 2008, and
    # '2009/10' were all played in 2010 — so we derive the year from the
    # date each match was actually played, not the label string).
    m["date_parsed"] = pd.to_datetime(m["date"], errors="coerce")
    season_year_map = m.groupby("season")["date_parsed"].agg(lambda s: s.dt.year.mode()[0])
    m["season_year"] = m["season"].map(season_year_map).astype(int)
    m = m.drop(columns=["date_parsed"])

    for col in ["team1", "team2", "toss_winner", "winner"]:
        m[col] = m[col].replace(TEAM_NAME_MAP)

    m["city"] = m["city"].fillna("Unknown")
    m["winner"] = m["winner"].fillna("No Result")
    m["result_margin"] = m["result_margin"].fillna(0)
    m["player_of_match"] = m["player_of_match"].fillna("Unknown")
    m["date"] = pd.to_datetime(m["date"], errors="coerce")

    before = len(m)
    m = m.drop_duplicates(subset=["id"])
    log.info(f"  removed {before - len(m)} duplicate match rows")

    return m


def clean_deliveries(deliveries: pd.DataFrame, valid_match_ids: set) -> pd.DataFrame:
    log.info("TRANSFORM: cleaning deliveries table")
    d = deliveries.copy()

    for col in ["batting_team", "bowling_team"]:
        d[col] = d[col].replace(TEAM_NAME_MAP)

    d["extras_type"] = d["extras_type"].fillna("none")
    d["dismissal_kind"] = d["dismissal_kind"].fillna("not out")
    d["player_dismissed"] = d["player_dismissed"].fillna("NA")
    d["fielder"] = d["fielder"].fillna("NA")

    before = len(d)
    d = d[d["match_id"].isin(valid_match_ids)]
    log.info(f"  dropped {before - len(d)} orphan delivery rows (no matching match_id)")

    d["is_boundary_4"] = (d["batsman_runs"] == 4).astype(int)
    d["is_boundary_6"] = (d["batsman_runs"] == 6).astype(int)
    d["is_dot_ball"] = (d["total_runs"] == 0).astype(int)
    d["phase"] = pd.cut(
        d["over"], bins=[-1, 5, 14, 20],
        labels=["Powerplay (1-6)", "Middle (7-15)", "Death (16-20)"]
    )
    return d


def build_star_schema(matches: pd.DataFrame, deliveries: pd.DataFrame):
    log.info("TRANSFORM: building dimension & fact tables")

    # DIM: teams
    all_teams = sorted(set(matches["team1"]) | set(matches["team2"]))
    dim_teams = pd.DataFrame({"team_id": range(1, len(all_teams) + 1), "team_name": all_teams})

    # DIM: venues
    all_venues = sorted(matches["venue"].dropna().unique())
    dim_venues = pd.DataFrame({"venue_id": range(1, len(all_venues) + 1), "venue_name": all_venues})
    venue_city = matches[["venue", "city"]].drop_duplicates(subset=["venue"])
    dim_venues = dim_venues.merge(venue_city, left_on="venue_name", right_on="venue", how="left").drop(columns=["venue"])

    # DIM: players (from deliveries — batters, bowlers, fielders)
    players = pd.unique(pd.concat([
        deliveries["batter"], deliveries["bowler"], deliveries["non_striker"]
    ]))
    players = sorted([p for p in players if p and p != "NA"])
    dim_players = pd.DataFrame({"player_id": range(1, len(players) + 1), "player_name": players})

    # DIM: date
    dim_date = matches[["date", "season_year"]].dropna().drop_duplicates().rename(columns={"date": "full_date"})
    dim_date["date_id"] = range(1, len(dim_date) + 1)
    dim_date["year"] = dim_date["full_date"].dt.year
    dim_date["month"] = dim_date["full_date"].dt.month
    dim_date["day_name"] = dim_date["full_date"].dt.day_name()

    # FACT: matches
    fact_matches = matches.merge(dim_teams.add_prefix("team1_"), left_on="team1", right_on="team1_team_name", how="left") \
        .rename(columns={"team1_team_id": "team1_id"})
    fact_matches = fact_matches.merge(dim_teams.add_prefix("team2_"), left_on="team2", right_on="team2_team_name", how="left") \
        .rename(columns={"team2_team_id": "team2_id"})
    fact_matches = fact_matches.merge(dim_venues[["venue_name", "venue_id"]], left_on="venue", right_on="venue_name", how="left")

    fact_matches = fact_matches[[
        "id", "season_year", "date", "venue_id", "team1_id", "team2_id",
        "team1", "team2", "toss_winner", "toss_decision", "winner", "result",
        "result_margin", "target_runs", "target_overs", "player_of_match"
    ]].rename(columns={"id": "match_id"})

    # FACT: deliveries (slim — keep names + ids via merge for query convenience)
    fact_deliveries = deliveries.copy()

    log.info(f"  dim_teams: {len(dim_teams)} | dim_venues: {len(dim_venues)} | "
             f"dim_players: {len(dim_players)} | dim_date: {len(dim_date)}")
    log.info(f"  fact_matches: {len(fact_matches):,} | fact_deliveries: {len(fact_deliveries):,}")

    return dim_teams, dim_venues, dim_players, dim_date, fact_matches, fact_deliveries


def load(dim_teams, dim_venues, dim_players, dim_date, fact_matches, fact_deliveries):
    log.info(f"LOAD: writing star schema to SQLite -> {DB_PATH}")
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    conn = sqlite3.connect(DB_PATH)

    dim_teams.to_sql("dim_teams", conn, index=False)
    dim_venues.to_sql("dim_venues", conn, index=False)
    dim_players.to_sql("dim_players", conn, index=False)
    dim_date.to_sql("dim_date", conn, index=False)
    fact_matches.to_sql("fact_matches", conn, index=False)
    fact_deliveries.to_sql("fact_deliveries", conn, index=False)

    conn.execute("CREATE INDEX idx_fd_match ON fact_deliveries(match_id);")
    conn.execute("CREATE INDEX idx_fd_batter ON fact_deliveries(batter);")
    conn.execute("CREATE INDEX idx_fd_bowler ON fact_deliveries(bowler);")
    conn.execute("CREATE INDEX idx_fm_season ON fact_matches(season_year);")
    conn.commit()
    conn.close()
    log.info("LOAD complete.")


def run_data_quality_checks():
    log.info("DQ: running post-load data quality checks")
    conn = sqlite3.connect(DB_PATH)
    checks = {
        "fact_matches row count": "SELECT COUNT(*) FROM fact_matches",
        "fact_deliveries row count": "SELECT COUNT(*) FROM fact_deliveries",
        "matches with null winner": "SELECT COUNT(*) FROM fact_matches WHERE winner IS NULL",
        "orphaned deliveries (no match)": """
            SELECT COUNT(*) FROM fact_deliveries fd
            LEFT JOIN fact_matches fm ON fd.match_id = fm.match_id
            WHERE fm.match_id IS NULL
        """,
    }
    for name, q in checks.items():
        result = conn.execute(q).fetchone()[0]
        log.info(f"  [DQ] {name}: {result}")
    conn.close()


def main():
    start = time.time()
    log.info("=" * 60)
    log.info("IPL WAREHOUSE ETL — START")
    log.info("=" * 60)

    matches, deliveries = extract()
    matches_clean = clean_matches(matches)
    deliveries_clean = clean_deliveries(deliveries, set(matches_clean["id"]))
    dim_teams, dim_venues, dim_players, dim_date, fact_matches, fact_deliveries = build_star_schema(
        matches_clean, deliveries_clean
    )
    load(dim_teams, dim_venues, dim_players, dim_date, fact_matches, fact_deliveries)
    run_data_quality_checks()

    elapsed = time.time() - start
    log.info("=" * 60)
    log.info(f"ETL PIPELINE COMPLETE in {elapsed:.2f}s")
    log.info("=" * 60)


if __name__ == "__main__":
    main()
