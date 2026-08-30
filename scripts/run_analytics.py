"""
Executes the analytical SQL layer against the IPL warehouse and renders
chart screenshots for the portfolio + README.

Design intent: clean, editorial, light — the kind of chart a human analyst
would hand-tune in a report, not a default dark dashboard theme.
"""
import sqlite3
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "ipl_warehouse.db")
SHOTS_DIR = os.path.join(BASE_DIR, "screenshots")
os.makedirs(SHOTS_DIR, exist_ok=True)

# ---- palette: warm, muted, paper-like — not neon-on-navy ----
PAPER = "#faf8f4"
INK = "#2b2b28"
MUTED = "#7a766d"
GRID = "#e4e0d6"
NAVY = "#3d5a6c"
TERRACOTTA = "#c1694f"
OLIVE = "#8a9a5b"
GOLD = "#d1a04f"

# Official-ish IPL franchise colors, used to color team-specific bars
TEAM_COLORS = {
    "Mumbai Indians": "#0561A5",
    "Chennai Super Kings": "#F2C61A",
    "Royal Challengers Bangalore": "#B8191F",
    "Royal Challengers Bengaluru": "#B8191F",
    "Kolkata Knight Riders": "#5B2A86",
    "Delhi Capitals": "#17479E",
    "Delhi Daredevils": "#17479E",
    "Rajasthan Royals": "#C71C82",
    "Sunrisers Hyderabad": "#E4691B",
    "Punjab Kings": "#D11D2C",
    "Kings XI Punjab": "#D11D2C",
    "Gujarat Titans": "#15233C",
    "Lucknow Super Giants": "#00A9E0",
    "Deccan Chargers": "#1B3A6B",
    "Pune Warriors India": "#B0342D",
    "Rising Pune Supergiants": "#7695B0",
    "Gujarat Lions": "#E2571C",
}
DEFAULT_TEAM_COLOR = NAVY

plt.rcParams.update({
    "figure.facecolor": PAPER,
    "axes.facecolor": PAPER,
    "savefig.facecolor": PAPER,
    "axes.edgecolor": GRID,
    "axes.labelcolor": INK,
    "text.color": INK,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "font.family": "Lora",
    "font.size": 11,
    "axes.titleweight": "bold",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.spines.left": False,
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.8,
    "figure.dpi": 140,
})

conn = sqlite3.connect(DB_PATH)


def q(sql):
    return pd.read_sql_query(sql, conn)


def style_ax(ax, title, subtitle=None):
    ax.set_title(title, fontsize=14.5, pad=(26 if subtitle else 14), loc="left", color=INK)
    if subtitle:
        ax.text(0, 1.04, subtitle, transform=ax.transAxes, fontsize=9.5,
                 color=MUTED, style="italic")
    ax.tick_params(length=0)


# ---- 1. Team win % ----
df = q("""
SELECT team, COUNT(*) AS matches_played,
       SUM(CASE WHEN winner = team THEN 1 ELSE 0 END) AS wins,
       ROUND(100.0*SUM(CASE WHEN winner=team THEN 1 ELSE 0 END)/COUNT(*),2) AS win_pct
FROM (
    SELECT match_id, team1 AS team, winner FROM fact_matches
    UNION ALL
    SELECT match_id, team2 AS team, winner FROM fact_matches
)
GROUP BY team HAVING matches_played >= 20
ORDER BY win_pct ASC
""")
df.to_csv(f"{BASE_DIR}/sql/output_team_win_pct.csv", index=False)

fig, ax = plt.subplots(figsize=(9, 6.2))
colors = [TEAM_COLORS.get(t, DEFAULT_TEAM_COLOR) for t in df["team"]]
edge_colors = ["#1a1a18" if v == df["win_pct"].max() else "none" for v in df["win_pct"]]
edge_widths = [1.6 if v == df["win_pct"].max() else 0 for v in df["win_pct"]]
bars = ax.barh(df["team"], df["win_pct"], color=colors, height=0.62, zorder=3,
                edgecolor=edge_colors, linewidth=edge_widths)
ax.set_xlim(0, df["win_pct"].max() * 1.18)
ax.xaxis.grid(True); ax.yaxis.grid(False)
for b, v in zip(bars, df["win_pct"]):
    ax.text(v + 1, b.get_y() + b.get_height()/2, f"{v:.1f}%", va="center",
            fontsize=9.5, color=INK, fontweight="medium")
style_ax(ax, "Who actually wins in the IPL?", "Win percentage by franchise, 2008–2024 (min. 20 matches played) — bars in each team's own colors")
ax.set_xlabel("")
plt.tight_layout()
plt.savefig(f"{SHOTS_DIR}/01_team_win_pct.png")
plt.close()

# ---- 2. Toss impact ----
df2 = q("""
SELECT toss_decision, COUNT(*) AS total_matches,
       SUM(CASE WHEN toss_winner=winner THEN 1 ELSE 0 END) AS toss_winner_won,
       ROUND(100.0*SUM(CASE WHEN toss_winner=winner THEN 1 ELSE 0 END)/COUNT(*),2) AS win_pct
FROM fact_matches
WHERE result IN ('runs','wickets')
GROUP BY toss_decision
""")
fig, ax = plt.subplots(figsize=(6, 5.6))
bars = ax.bar(df2["toss_decision"].str.title(), df2["win_pct"], color=[NAVY, TERRACOTTA], width=0.46, zorder=3)
ax.axhline(50, color=MUTED, lw=1, ls=(0, (4, 3)), zorder=2)
ax.text(1.28, 50.6, "coin-flip line", fontsize=8.5, color=MUTED, style="italic")
ax.set_ylim(0, 78)
ax.yaxis.grid(True); ax.xaxis.grid(False)
for b, v in zip(bars, df2["win_pct"]):
    ax.text(b.get_x()+b.get_width()/2, v+1.8, f"{v:.1f}%", ha="center", fontweight="bold", fontsize=12, color=INK)
style_ax(ax, "Does winning the toss matter?", "Win rate after winning the toss, by decision made")
plt.tight_layout()
plt.savefig(f"{SHOTS_DIR}/02_toss_impact.png")
plt.close()

# ---- 3. Phase-wise economy ----
df3 = q("""
SELECT phase, ROUND(AVG(total_runs),3) AS avg_runs_per_ball,
       ROUND(100.0*SUM(is_dot_ball)/COUNT(*),2) AS dot_pct
FROM fact_deliveries GROUP BY phase
""")
order = ["Powerplay (1-6)", "Middle (7-15)", "Death (16-20)"]
labels = ["Powerplay\n(overs 1-6)", "Middle\n(overs 7-15)", "Death\n(overs 16-20)"]
df3["phase"] = pd.Categorical(df3["phase"], order)
df3 = df3.sort_values("phase")

fig, axes = plt.subplots(1, 2, figsize=(11, 5))
axes[0].bar(labels, df3["avg_runs_per_ball"], color=[NAVY, OLIVE, TERRACOTTA], width=0.55, zorder=3)
axes[0].yaxis.grid(True); axes[0].xaxis.grid(False)
for i, v in enumerate(df3["avg_runs_per_ball"]):
    axes[0].text(i, v + 0.02, f"{v:.2f}", ha="center", fontsize=10, fontweight="bold", color=INK)
style_ax(axes[0], "Run rate climbs late", "Average runs per ball, by phase")

axes[1].bar(labels, df3["dot_pct"], color=[NAVY, OLIVE, TERRACOTTA], width=0.55, zorder=3)
axes[1].yaxis.grid(True); axes[1].xaxis.grid(False)
for i, v in enumerate(df3["dot_pct"]):
    axes[1].text(i, v + 0.6, f"{v:.1f}%", ha="center", fontsize=10, fontweight="bold", color=INK)
style_ax(axes[1], "...but so does risk", "Dot-ball percentage, by phase")

plt.tight_layout()
plt.savefig(f"{SHOTS_DIR}/03_phase_analysis.png")
plt.close()

# ---- 4. Orange cap leaders by season ----
df4 = q("""
WITH batter_season_runs AS (
    SELECT fm.season_year, fd.batter, SUM(fd.batsman_runs) AS runs
    FROM fact_deliveries fd JOIN fact_matches fm ON fd.match_id = fm.match_id
    GROUP BY fm.season_year, fd.batter
), ranked AS (
    SELECT *, RANK() OVER (PARTITION BY season_year ORDER BY runs DESC) AS rnk
    FROM batter_season_runs
)
SELECT season_year, batter, runs FROM ranked WHERE rnk = 1 ORDER BY season_year
""")
df4.to_csv(f"{BASE_DIR}/sql/output_orange_cap_by_season.csv", index=False)

fig, ax = plt.subplots(figsize=(11.5, 5.8))
bars = ax.bar(df4["season_year"].astype(str), df4["runs"], color=GOLD, width=0.6, zorder=3,
              edgecolor=INK, linewidth=0.4)
ax.yaxis.grid(True); ax.xaxis.grid(False)
for i, (name, runs) in enumerate(zip(df4["batter"], df4["runs"])):
    last = name.split()[-1]
    ax.text(i, runs + 15, last, ha="center", rotation=90, fontsize=8, color=INK, va="bottom")
style_ax(ax, "The Orange Cap, season by season", "Leading run-scorer's total each IPL season")
plt.xticks(rotation=0, fontsize=9)
ax.set_ylim(0, df4["runs"].max() * 1.32)
plt.tight_layout()
plt.savefig(f"{SHOTS_DIR}/04_orange_cap_by_season.png")
plt.close()

# ---- 5. Best economy bowlers ----
df5 = q("""
WITH bowler_stats AS (
    SELECT bowler,
        SUM(CASE WHEN extras_type NOT IN ('byes','legbyes') THEN total_runs ELSE batsman_runs END) AS runs_conceded,
        COUNT(CASE WHEN extras_type NOT IN ('wides','noballs') THEN 1 END) AS legal_balls,
        SUM(CASE WHEN is_wicket=1 AND dismissal_kind NOT IN ('run out','retired hurt','obstructing the field') THEN 1 ELSE 0 END) AS wickets
    FROM fact_deliveries GROUP BY bowler
)
SELECT bowler, wickets, ROUND(runs_conceded/(legal_balls/6.0),2) AS economy_rate
FROM bowler_stats WHERE wickets >= 60 ORDER BY economy_rate DESC LIMIT 12
""")
fig, ax = plt.subplots(figsize=(9, 6.2))
colors = [TERRACOTTA if i == len(df5)-1 else NAVY for i in range(len(df5))]
bars = ax.barh(df5["bowler"], df5["economy_rate"], color=colors, height=0.62, zorder=3)
ax.xaxis.grid(True); ax.yaxis.grid(False)
for b, v in zip(bars, df5["economy_rate"]):
    ax.text(v + 0.08, b.get_y()+b.get_height()/2, f"{v:.2f}", va="center", fontsize=9.5, color=INK)
style_ax(ax, "The most economical bowlers in IPL history", "Career economy rate, min. 60 wickets — lower is better, best at bottom")
plt.tight_layout()
plt.savefig(f"{SHOTS_DIR}/05_best_economy_bowlers.png")
plt.close()

conn.close()
print("Analytics complete (human-styled). Screenshots written to:", SHOTS_DIR)
