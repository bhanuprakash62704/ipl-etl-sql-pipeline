-- ============================================================
-- IPL Data Warehouse — Analytics Queries
-- Demonstrates: CTEs, window functions, aggregate functions,
-- self-joins, ranking, and business-metric derivation.
-- ============================================================

-- 1. Orange Cap race: top 10 run scorers per season (window function: RANK)
WITH batter_season_runs AS (
    SELECT
        fm.season_year,
        fd.batter,
        SUM(fd.batsman_runs) AS runs,
        COUNT(DISTINCT fd.match_id) AS innings_played
    FROM fact_deliveries fd
    JOIN fact_matches fm ON fd.match_id = fm.match_id
    GROUP BY fm.season_year, fd.batter
)
SELECT season_year, batter, runs, innings_played,
       RANK() OVER (PARTITION BY season_year ORDER BY runs DESC) AS season_rank
FROM batter_season_runs
QUALIFY season_rank <= 10
ORDER BY season_year DESC, season_rank;
-- NOTE: SQLite has no QUALIFY; see analytics_queries.py for the portable version.

-- 2. Purple Cap race: top wicket-takers per season
WITH bowler_wickets AS (
    SELECT fm.season_year, fd.bowler, COUNT(*) AS wickets
    FROM fact_deliveries fd
    JOIN fact_matches fm ON fd.match_id = fm.match_id
    WHERE fd.is_wicket = 1
      AND fd.dismissal_kind NOT IN ('run out', 'retired hurt', 'obstructing the field')
    GROUP BY fm.season_year, fd.bowler
)
SELECT season_year, bowler, wickets,
       RANK() OVER (PARTITION BY season_year ORDER BY wickets DESC) AS season_rank
FROM bowler_wickets;

-- 3. Team win percentage, sorted (aggregate + CASE)
SELECT
    team,
    COUNT(*) AS matches_played,
    SUM(CASE WHEN winner = team THEN 1 ELSE 0 END) AS wins,
    ROUND(100.0 * SUM(CASE WHEN winner = team THEN 1 ELSE 0 END) / COUNT(*), 2) AS win_pct
FROM (
    SELECT match_id, team1 AS team, winner FROM fact_matches
    UNION ALL
    SELECT match_id, team2 AS team, winner FROM fact_matches
)
GROUP BY team
HAVING matches_played >= 20
ORDER BY win_pct DESC;

-- 4. Toss impact on match outcome
SELECT
    toss_decision,
    COUNT(*) AS total_matches,
    SUM(CASE WHEN toss_winner = winner THEN 1 ELSE 0 END) AS toss_winner_also_won,
    ROUND(100.0 * SUM(CASE WHEN toss_winner = winner THEN 1 ELSE 0 END) / COUNT(*), 2) AS win_pct_after_toss
FROM fact_matches
WHERE result = 'runs' OR result = 'wickets'
GROUP BY toss_decision;

-- 5. Phase-wise scoring economy (Powerplay vs Middle vs Death overs)
SELECT
    phase,
    ROUND(AVG(total_runs), 3) AS avg_runs_per_ball,
    SUM(is_boundary_4) AS fours,
    SUM(is_boundary_6) AS sixes,
    ROUND(100.0 * SUM(is_dot_ball) / COUNT(*), 2) AS dot_ball_pct
FROM fact_deliveries
GROUP BY phase;

-- 6. Best strike rate among batters with 1000+ career runs (min-volume filter pattern)
WITH batter_stats AS (
    SELECT
        batter,
        SUM(batsman_runs) AS total_runs,
        COUNT(*) AS balls_faced
    FROM fact_deliveries
    WHERE extras_type NOT IN ('wides')
    GROUP BY batter
)
SELECT batter, total_runs, balls_faced,
       ROUND(100.0 * total_runs / balls_faced, 2) AS strike_rate
FROM batter_stats
WHERE total_runs >= 1000
ORDER BY strike_rate DESC
LIMIT 15;

-- 7. Best economy rate among bowlers with 60+ wickets
WITH bowler_stats AS (
    SELECT
        bowler,
        SUM(CASE WHEN extras_type NOT IN ('byes','legbyes') THEN total_runs ELSE batsman_runs END) AS runs_conceded,
        COUNT(CASE WHEN extras_type NOT IN ('wides','noballs') THEN 1 END) AS legal_balls,
        SUM(CASE WHEN is_wicket = 1 AND dismissal_kind NOT IN ('run out','retired hurt','obstructing the field') THEN 1 ELSE 0 END) AS wickets
    FROM fact_deliveries
    GROUP BY bowler
)
SELECT bowler, wickets, runs_conceded,
       ROUND(runs_conceded / (legal_balls / 6.0), 2) AS economy_rate
FROM bowler_stats
WHERE wickets >= 60
ORDER BY economy_rate ASC
LIMIT 15;

-- 8. Head-to-head record between two specific teams (self-join style filter)
SELECT
    team1, team2, winner, COUNT(*) AS matches
FROM fact_matches
WHERE (team1 = 'Mumbai Indians' AND team2 = 'Chennai Super Kings')
   OR (team1 = 'Chennai Super Kings' AND team2 = 'Mumbai Indians')
GROUP BY winner
ORDER BY matches DESC;

-- 9. Venue analysis: average first-innings score, highest-scoring grounds
SELECT
    v.venue_name,
    COUNT(DISTINCT fm.match_id) AS matches_hosted,
    ROUND(AVG(fm.target_runs), 1) AS avg_1st_innings_score
FROM fact_matches fm
JOIN dim_venues v ON fm.venue_id = v.venue_id
WHERE fm.target_runs IS NOT NULL
GROUP BY v.venue_name
HAVING matches_hosted >= 10
ORDER BY avg_1st_innings_score DESC
LIMIT 10;

-- 10. Running cumulative team win count by season (window function: SUM OVER)
WITH season_wins AS (
    SELECT season_year, winner AS team, COUNT(*) AS wins
    FROM fact_matches
    WHERE winner NOT IN ('No Result')
    GROUP BY season_year, winner
)
SELECT
    season_year, team, wins,
    SUM(wins) OVER (PARTITION BY team ORDER BY season_year) AS cumulative_wins
FROM season_wins
ORDER BY team, season_year;

-- 11. Most successful chases (highest target successfully chased down)
SELECT match_id, season_year, team1, team2, winner, target_runs, venue_id
FROM fact_matches
WHERE result = 'wickets'
ORDER BY target_runs DESC
LIMIT 10;

-- 12. Player of the Match — most frequent winners (career recognition)
SELECT player_of_match, COUNT(*) AS awards
FROM fact_matches
WHERE player_of_match != 'Unknown'
GROUP BY player_of_match
ORDER BY awards DESC
LIMIT 10;
