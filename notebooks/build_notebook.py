"""Builds notebooks/f1_strategy_analysis.ipynb (markdown + code cells).

Usage (database running, .venv active):
    python notebooks/build_notebook.py notebooks/f1_strategy_analysis.ipynb
    jupyter nbconvert --to notebook --execute --inplace notebooks/f1_strategy_analysis.ipynb
"""

import sys

import nbformat as nbf

md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
cells = []

cells.append(md("""# F1 2024–2025 — strategy and tyres

Charts built on the warehouse data (MySQL, views from `sql/views.sql`). Sections 1–7 look at the 2024 season in detail; section 8 onwards compares 2025 with 2024. The notebook only reads data, so load both seasons first:

```bash
docker compose up -d
python main.py --year 2024 --round all
python main.py --year 2025 --round all
```

Run: `jupyter notebook notebooks/f1_strategy_analysis.ipynb` (with `.venv` active)."""))

cells.append(code('''import os
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# The notebook lives in notebooks/; work from the project root (.env, sql/)
ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

from query import run_query  # noqa: E402
from src.load import get_db_connection  # noqa: E402


def sql(query: str, params: tuple = ()) -> pd.DataFrame:
    """Run a SELECT against the warehouse and return a DataFrame."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(query, params)
        return pd.DataFrame(cursor.fetchall(), columns=[c[0] for c in cursor.description])
    finally:
        conn.close()


def analysis(name: str) -> pd.DataFrame:
    """Result of a ready-made query from sql/analysis/."""
    return run_query(ROOT / "sql" / "analysis" / name)


# --- Chart style: light surface, thin marks, quiet grid and axes ---
SURFACE, INK, INK_2 = "#ffffff", "#191919", "#666666"
GRID, AXIS = "#e7e7e7", "#c2c2c2"
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]  # fixed categorical order
BETTER, WORSE = "#257de0", "#ec4647"  # diverging pair: blue / red

plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "figure.dpi": 110, "figure.figsize": (10, 5),
    "font.family": "sans-serif",
    "font.sans-serif": ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
    "font.size": 10,
    "text.color": INK, "axes.labelcolor": INK_2, "xtick.color": INK_2, "ytick.color": INK_2,
    "axes.edgecolor": AXIS, "axes.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.titlesize": 13, "axes.titleweight": "bold", "axes.titlelocation": "left",
    "axes.titlepad": 22,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "grid.linestyle": "-",
    "axes.axisbelow": True, "lines.linewidth": 2, "legend.frameon": False,
})


IMAGES = ROOT / "docs" / "images"
IMAGES.mkdir(parents=True, exist_ok=True)


def save(fig, name):
    """Save the chart to docs/images/ (used in the README)."""
    fig.savefig(IMAGES / f"{name}.png", dpi=150, bbox_inches="tight")


def subtitle(ax, text):
    ax.text(0, 1.02, text, transform=ax.transAxes, color=INK_2, fontsize=10, va="bottom")
'''))

# 1. Gap to winner
cells.append(md("""## 1. Imola: Norris chases Verstappen

Gap to the winner at the end of every lap (difference in session time). Laps where only one of the two drivers had already pitted are left out, otherwise ~25 s jumps would dominate the chart. Over the last 20 laps Norris took a few tenths per lap out of the lead and finished 0.7 s behind."""))
cells.append(code('''RACE = 202407  # 2024 Emilia Romagna GP
TOP = ["VER", "NOR", "LEC", "PIA"]

laps = sql(
    """SELECT driver_code, lap_number, lap_end_session_ms, stint_number,
              is_pit_in_lap OR is_pit_out_lap AS pit_lap
       FROM fact_laps WHERE race_id = %s""",
    (RACE,),
)
wide = laps.pivot(index="lap_number", columns="driver_code")
times, stints, pit = wide["lap_end_session_ms"], wide["stint_number"], wide["pit_lap"].astype(bool)
gap_to_winner = times[TOP].sub(times["VER"], axis=0) / 1000

# Skip the pit cycle: different stint numbers, or an in/out lap for either driver
pit_cycle = stints[TOP].ne(stints["VER"], axis=0) | pit[TOP] | pit[["VER"]].values
gap_to_winner = gap_to_winner.mask(pit_cycle)

fig, ax = plt.subplots()
for color, driver in zip(SERIES, TOP):
    series = gap_to_winner[driver]
    ax.plot(series.index, series.values, color=color, label=driver)
    if driver != "VER":  # VER is the reference line (0 s)
        last = series.dropna()
        ax.text(last.index[-1] + 0.8, last.values[-1], f"{driver}  +{last.values[-1]:.1f} s",
                color=INK, va="center", fontsize=9)

ax.set_xlim(1, gap_to_winner.index.max() + 9)
ax.set_xlabel("Lap")
ax.set_ylabel("Gap to winner (s)")
ax.set_title("Imola 2024: Norris finishes 0.7 s behind Verstappen")
subtitle(ax, "Gap at the end of each lap; breaks in the lines = pit stop cycle")
ax.legend(loc="lower left", ncols=4)
ax.set_ylim(bottom=max(16, gap_to_winner.max().max() + 1), top=-1)
save(fig, "gap_to_winner_imola")
plt.show()
'''))

# 2. Stint degradation explainer
cells.append(md("""## 2. How tyre degradation is computed

Each point is a clean lap from one stint (no pit laps, SC/VSC or deleted laps). The slope of the line, `deg_raw_ms_per_lap` in the `v_stint_degradation` view, is how much slower every extra lap on this tyre gets.

During the stint the car also burns fuel and gets faster, which hides part of the tyre wear. The view adds a per-race fuel effect back: about 110 kg of fuel spread over the race distance at ~30 ms per kg (~58 ms per lap in Bahrain). The result is `deg_ms_per_lap`, the fuel-corrected degradation used in every analysis."""))
cells.append(code('''RACE, DRIVER, STINT = 202401, "VER", 2  # 2024 Bahrain, second stint (HARD)

stint = sql(
    """SELECT tyre_life, lap_time_ms FROM fact_laps
       WHERE race_id = %s AND driver_code = %s AND stint_number = %s
         AND is_valid_pace_lap = TRUE AND tyre_life IS NOT NULL
       ORDER BY tyre_life""",
    (RACE, DRIVER, STINT),
)
x, y = stint["tyre_life"].astype(float), stint["lap_time_ms"].astype(float) / 1000
slope, intercept = np.polyfit(x, y, 1)
fuel_ms = float(sql(
    """SELECT fuel_effect_ms_per_lap FROM v_stint_degradation
       WHERE race_id = %s AND driver_code = %s AND stint_number = %s""",
    (RACE, DRIVER, STINT),
).iloc[0, 0])

fig, ax = plt.subplots(figsize=(10, 4.5))
ax.plot(x, intercept + slope * x, color=INK_2, linewidth=1.5, zorder=1)
ax.scatter(x, y, s=40, color=SERIES[0], edgecolors=SURFACE, linewidths=2, zorder=2)
ax.annotate(
    f"+{slope * 1000:.0f} ms per lap of tyre age measured\\n"
    f"+{slope * 1000 + fuel_ms:.0f} ms after fuel correction (+{fuel_ms:.0f})",
    xy=(x.iloc[-1], intercept + slope * x.iloc[-1]),
    xytext=(-10, 18), textcoords="offset points", ha="right", color=INK,
)
ax.set_xlabel("Tyre age (laps)")
ax.set_ylabel("Lap time (s)")
ax.set_title("Bahrain 2024: Verstappen on the hard tyre")
subtitle(ax, f"Second stint, {len(stint)} clean laps, regression line")
save(fig, "stint_degradation_example")
plt.show()
'''))

# 3. Medium degradation by track
cells.append(md("""## 3. Where tyres degraded fastest

Average fuel-corrected degradation of the medium compound in each race, from at least 5 stints; one compound so that tracks can be compared. The few values still below zero (Qatar, Monaco) are races where something other than fuel made laps faster during a stint, such as track evolution or drivers managing pace. Wet races (`is_wet_race` in `v_race_conditions`: Canada, Britain, São Paulo) are left out: on a drying track lap times fall regardless of the tyres."""))
cells.append(code('''deg_all = analysis("01_tyre_degradation_by_track.sql")
deg = deg_all[deg_all["season"] == 2024]
medium = (
    deg[
        (deg["compound_name"] == "MEDIUM")
        & (deg["stints"] >= 5)
        & (deg["is_wet_race"] == 0)
    ]
    .assign(avg_deg_ms_per_lap=lambda d: d["avg_deg_ms_per_lap"].astype(float))
    .sort_values("avg_deg_ms_per_lap")
)
labels = medium["grand_prix_name"].str.replace(" Grand Prix", "")

fig, ax = plt.subplots(figsize=(10, 6))
ax.barh(labels, medium["avg_deg_ms_per_lap"], height=0.6, color=SERIES[0])
ax.axvline(0, color=AXIS, linewidth=0.8)
for label, value in zip(labels, medium["avg_deg_ms_per_lap"]):
    ax.text(value + (2 if value >= 0 else -2), label, f"{value:.0f}", va="center",
            ha="left" if value >= 0 else "right", color=INK, fontsize=9)
ax.grid(axis="y", visible=False)
ax.set_xlabel("Degradation (ms per lap of tyre age)")
ax.set_title("Medium compound: tyres wore fastest in Las Vegas and China")
subtitle(ax, "Average over stints in the race, fuel-corrected; wet races excluded")
save(fig, "degradation_by_track")
plt.show()
'''))

# 4. Team tyre management
cells.append(md("""## 4. Who managed tyres best

Degradation of each stint compared with the field average in the same race on the same compound (this removes the track effect), averaged per team, dry races only. Left of zero means tyres wore more slowly than for rivals. The fuel correction is constant within a race, so it does not change this ranking."""))
cells.append(code('''teams_all = analysis("02_tyre_management_by_team.sql")
teams = teams_all[teams_all["season"] == 2024].assign(
    value=lambda d: d["avg_deg_vs_field_ms_per_lap"].astype(float)
).sort_values("value", ascending=False)
colors = [BETTER if v < 0 else WORSE for v in teams["value"]]

fig, ax = plt.subplots(figsize=(10, 5))
ax.barh(teams["team_name"], teams["value"], height=0.6, color=colors)
ax.axvline(0, color=AXIS, linewidth=0.8)
for name, value in zip(teams["team_name"], teams["value"]):
    ax.text(value + (0.25 if value >= 0 else -0.25), name, f"{value:+.1f}",
            va="center", ha="left" if value >= 0 else "right", color=INK, fontsize=9)
ax.set_xlim(teams["value"].min() - 2.5, teams["value"].max() + 2)
ax.grid(axis="y", visible=False)
ax.set_xlabel("Degradation vs field (ms per lap of tyre age)")
ax.set_title("RB were the gentlest on their tyres, Alpine the hardest")
subtitle(ax, "Blue: slower wear than the field average, red: faster. Differences of a few ms are small.")
save(fig, "tyre_management_by_team")
plt.show()
'''))

# 5. Undercut success
cells.append(md("""## 5. Undercut success rate

Green-flag duels: the attacker runs within 5 s of a rival and pits 1–5 laps earlier. A successful undercut means the attacker is ahead once both have pitted. Attempts are few (6–16 per team), so differences between teams are only indicative."""))
cells.append(code('''undercut_all = analysis("04_undercut_success_by_team.sql")
undercut = undercut_all[undercut_all["season"] == 2024].assign(
    pct=lambda d: d["success_pct"].astype(float)
).sort_values("pct")
overall = undercut["successful"].astype(int).sum() / undercut["attempts"].astype(int).sum() * 100

fig, ax = plt.subplots(figsize=(10, 5))
ax.barh(undercut["team_name"], undercut["pct"], height=0.6, color=SERIES[0])
ax.axvline(overall, color=INK_2, linewidth=1)
ax.text(overall + 1, len(undercut) - 0.4, f"whole field: {overall:.0f}%", color=INK_2, fontsize=9)
for name, pct, ok, n in zip(undercut["team_name"], undercut["pct"], undercut["successful"], undercut["attempts"]):
    ax.text(pct + 1, name, f"{int(ok)}/{int(n)}", va="center", color=INK, fontsize=9)
ax.set_xlim(0, 100)
ax.grid(axis="y", visible=False)
ax.set_xlabel("Successful undercuts (%)")
ax.set_title("The undercut works in fewer than half of attempts")
subtitle(ax, "Labels: successful / all attempts")
save(fig, "undercut_success_by_team")
plt.show()
'''))

# 6. Winning margins
cells.append(md("""## 6. Winning margin in every race

Gap from P2 to the winner at the finish. Belgium shows the on-track order (Russell), not the result after his disqualification."""))
cells.append(code('''margins_all = analysis("06_season_winning_margins.sql")
margins = margins_all[margins_all["season"] == 2024].assign(
    margin=lambda d: d["margin_to_p2_s"].astype(float)
)

fig, ax = plt.subplots(figsize=(11, 5))
ax.bar(margins["round_number"], margins["margin"], width=0.6, color=SERIES[0])
for rnd, value, winner in zip(margins["round_number"], margins["margin"], margins["winner"]):
    ax.text(rnd, value + 0.4, winner, ha="center", color=INK_2, fontsize=8)
ax.set_xticks(margins["round_number"])
ax.grid(axis="x", visible=False)
ax.set_xlabel("Round")
ax.set_ylabel("Margin over P2 (s)")
ax.set_title("Seven different winners, half the races decided by under 7 s")
subtitle(ax, "Margin at the finish; winner code above each bar")
save(fig, "winning_margins")
plt.show()

margins[["round_number", "grand_prix_name", "winner", "margin_to_p2_s", "laps_led", "race_laps"]]
'''))

# 7. Track temperature vs degradation
cells.append(md("""## 7. Does track temperature explain degradation?

Each point is one dry race: average track temperature during the race (`fact_weather`, about one sample per minute) against fuel-corrected medium-compound degradation. If heat drove tyre wear, the points would rise to the right. They do not: the coldest race, Las Vegas, had the highest degradation, which fits graining on a cold track. `07_track_temperature_vs_degradation.sql` checks the same within each race (stints at different temperatures on the same track) and finds no consistent effect either. The track layout and surface matter more than the temperature."""))
cells.append(code('''medium_dry = deg[
    (deg["compound_name"] == "MEDIUM") & (deg["stints"] >= 5) & (deg["is_wet_race"] == 0)
].assign(
    temp=lambda d: d["avg_track_temp_c"].astype(float),
    value=lambda d: d["avg_deg_ms_per_lap"].astype(float),
    label=lambda d: d["grand_prix_name"].str.replace(" Grand Prix", ""),
)
r = np.corrcoef(medium_dry["temp"], medium_dry["value"])[0, 1]

fig, ax = plt.subplots(figsize=(10, 5.5))
ax.scatter(medium_dry["temp"], medium_dry["value"], s=60, color=SERIES[0],
           edgecolors=SURFACE, linewidths=2, zorder=2)
ax.axhline(0, color=AXIS, linewidth=0.8)
for _, row in medium_dry.iterrows():
    ax.annotate(row["label"], (row["temp"], row["value"]), xytext=(6, 4),
                textcoords="offset points", color=INK_2, fontsize=8)
ax.set_xlabel("Average track temperature during the race (°C)")
ax.set_ylabel("Degradation (ms per lap of tyre age)")
ax.set_title("Hotter tracks did not mean faster tyre wear")
subtitle(ax, f"Medium compound, dry races, fuel-corrected; correlation r = {r:.2f}")
save(fig, "track_temp_vs_degradation")
plt.show()

analysis("07_track_temperature_vs_degradation.sql")
'''))

# 8. Team tyre management 2024 vs 2025
cells.append(md("""## 8. Is tyre management stable between seasons?

The same measure as section 4 (degradation relative to the field in the same race and compound, dry races only), for both seasons. RB was renamed Racing Bulls in 2025 and is shown under the new name. Most teams moved a lot between seasons: McLaren went from the middle of the field to the top. Only the extremes held: Racing Bulls near the top and Alpine last in both years. With differences of a few ms per lap, a one-season ranking says little."""))
cells.append(code('''cmp = (
    teams_all.assign(
        team=lambda d: d["team_name"].replace({"RB": "Racing Bulls"}),
        value=lambda d: d["avg_deg_vs_field_ms_per_lap"].astype(float),
    )
    .pivot(index="team", columns="season", values="value")
    .sort_values(2025, ascending=False)
)

fig, ax = plt.subplots(figsize=(10, 5.5))
y = np.arange(len(cmp))
ax.hlines(y, cmp[2024], cmp[2025], color=GRID, linewidth=3, zorder=1)
ax.scatter(cmp[2024], y, s=70, color=SERIES[0], edgecolors=SURFACE, linewidths=2, zorder=2, label="2024")
ax.scatter(cmp[2025], y, s=70, color=SERIES[1], edgecolors=SURFACE, linewidths=2, zorder=3, label="2025")
ax.axvline(0, color=AXIS, linewidth=0.8)
ax.set_yticks(y, cmp.index)
ax.grid(axis="y", visible=False)
ax.set_xlabel("Degradation vs field (ms per lap of tyre age)")
ax.set_title("Tyre management rankings changed a lot between seasons")
subtitle(ax, "Left of zero: slower wear than the field average. Dry races only, RB shown as Racing Bulls.")
ax.legend(loc="upper right", ncols=2)
save(fig, "tyre_management_2024_vs_2025")
plt.show()
'''))

# 9. Teammate battles 2025
cells.append(md("""## 9. Teammate battles in 2025

For every team, the two drivers who raced together most often: how often each finished ahead (on-track order), and the average gap in clean-lap race pace (`08_teammate_battles.sql`). Pace also depends on strategy, so the gap is approximate. Hamilton's first Ferrari season stands out: Leclerc finished ahead in 20 of 24 races and was about 0.28 s per lap quicker."""))
cells.append(code('''mates = analysis("08_teammate_battles.sql")
mates = mates[(mates["season"] == 2025)].assign(
    gap=lambda d: d["avg_pace_gap_s"].astype(float),
    races=lambda d: d["races"].astype(int),
    ahead=lambda d: d["finished_ahead"].astype(int),
)
# Main pair per team = most races together; one row per pair: the faster driver
main = mates.loc[mates.groupby("team_name")["races"].idxmax()]
pairs = mates.merge(main[["team_name", "driver_code", "teammate"]], on="team_name", suffixes=("", "_m"))
pairs = pairs[
    ((pairs["driver_code"] == pairs["driver_code_m"]) & (pairs["teammate"] == pairs["teammate_m"]))
    | ((pairs["driver_code"] == pairs["teammate_m"]) & (pairs["teammate"] == pairs["driver_code_m"]))
]
faster = pairs[pairs["gap"] <= 0].assign(gap=lambda d: -d["gap"]).sort_values("gap")
labels = faster["driver_code"] + " vs " + faster["teammate"]

fig, ax = plt.subplots(figsize=(10, 5.5))
ax.barh(labels, faster["gap"], height=0.6, color=SERIES[0])
for label, gap, ahead, races in zip(labels, faster["gap"], faster["ahead"], faster["races"]):
    ax.text(gap + 0.015, label, f"{gap:.2f} s  ·  ahead {ahead}/{races}", va="center", color=INK, fontsize=9)
ax.set_xlim(0, faster["gap"].max() * 1.3)
ax.grid(axis="y", visible=False)
ax.set_xlabel("Race-pace advantage of the faster driver (s per clean lap)")
ax.set_title("2025: Verstappen dominated Tsunoda, Leclerc clearly ahead of Hamilton")
subtitle(ax, "Faster driver first; labels: pace gap and races finished ahead of the teammate")
save(fig, "teammate_battles_2025")
plt.show()
'''))

# 10. Title fight 2025
cells.append(md("""## 10. The 2025 title fight

Cumulative points from the official race results (`fact_results`, after penalties and disqualifications) for the top three drivers. Sprint points are not in the warehouse, so the totals are about 30 points lower than the official standings (Norris 423, Verstappen 421, Piastri 410), but the order is the same. For four races (Austria, Britain, Belgium, Singapore) the source has no official classification; their points are computed from the finishing order (`points_estimated`). Las Vegas shows both McLarens disqualified."""))
cells.append(code('''standings = sql("""
    SELECT r.round_number, f.driver_code, f.points
    FROM fact_results f JOIN dim_races r ON r.race_id = f.race_id
    WHERE r.season = 2025 AND f.driver_code IN ('NOR', 'VER', 'PIA')
    ORDER BY r.round_number
""")
cumulative = (
    standings.assign(points=lambda d: d["points"].astype(float))
    .pivot(index="round_number", columns="driver_code", values="points")
    .cumsum()
)

fig, ax = plt.subplots(figsize=(10, 5.5))
finals = cumulative.iloc[-1].sort_values(ascending=False)
last = cumulative.index[-1]
for i, (driver, total) in enumerate(finals.items()):
    color = SERIES[["NOR", "VER", "PIA"].index(driver)]
    ax.plot(cumulative.index, cumulative[driver], color=color)
    label_y = finals.iloc[0] - i * 16  # final totals are a few points apart: spread the labels
    ax.annotate(f"{driver}  {total:.0f}", xy=(last, total), xytext=(last + 1.2, label_y),
                va="center", color=INK, fontsize=9,
                arrowprops={"arrowstyle": "-", "color": color, "linewidth": 1})
ax.set_xlim(1, cumulative.index.max() + 3.5)
ax.set_xticks(cumulative.index)
ax.set_xlabel("Round")
ax.set_ylabel("Race points (cumulative)")
ax.set_title("2025: Piastri led from round 9 to 19, then Norris and Verstappen passed him")
subtitle(ax, "Official race results after penalties; sprint points not included")
save(fig, "title_fight_2025")
plt.show()

analysis("09_driver_standings.sql").query("season == 2025").head(5)
'''))

# 11. Season overview
cells.append(md("""## 11. 2024 vs 2025 at a glance"""))
cells.append(code('''sql("""
    SELECT r.season,
           COUNT(DISTINCT r.race_id) AS races,
           COUNT(*) AS laps,
           SUM(f.is_valid_pace_lap) AS clean_pace_laps,
           (SELECT COUNT(*) FROM v_pit_stops p JOIN dim_races r2 ON r2.race_id = p.race_id
             WHERE r2.season = r.season) AS pit_stops,
           (SELECT SUM(is_wet_race) FROM v_race_conditions c WHERE c.season = r.season) AS wet_races
    FROM fact_laps f JOIN dim_races r ON r.race_id = f.race_id
    GROUP BY r.season ORDER BY r.season
""")
'''))

nb = nbf.v4.new_notebook(cells=cells, metadata={
    "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
    "language_info": {"name": "python"},
})
nbf.write(nb, sys.argv[1])
print("ok", sys.argv[1])
