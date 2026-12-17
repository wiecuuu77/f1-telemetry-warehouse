# F1 Telemetry & Race Strategy Warehouse

[![CI](https://github.com/wiecuuu77/f1-telemetry-warehouse/actions/workflows/ci.yml/badge.svg)](https://github.com/wiecuuu77/f1-telemetry-warehouse/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![MySQL 8.0](https://img.shields.io/badge/MySQL-8.0-blue)

🇵🇱 [Wersja polska](README.pl.md)

A data warehouse for Formula 1 race strategy. A Python ETL pipeline pulls lap-by-lap data from the [FastF1](https://github.com/theOehrly/Fast-F1) library, cleans it and loads it into a star schema in MySQL (Docker). An SQL analytics layer on top answers strategy questions: how fast tyres degrade, which team manages them best, whether the undercut pays off, how the gap to the winner evolved during a race, and how the 2025 season compares with 2024.

**Two seasons in the warehouse:** 48 races · 53,295 laps · 45,001 clean pace laps · 1,591 pit stops · 1,979 analysed stints · 7,471 weather samples.

![Imola 2024: gap to the winner lap by lap](docs/images/gap_to_winner_imola.png)

---

## Contents

- [Key results](#key-results)
- [Architecture](#architecture)
- [Data model](#data-model)
- [Getting started](#getting-started)
- [Analytics layer](#analytics-layer)
- [Design decisions and data quality](#design-decisions-and-data-quality)
- [Tests and CI](#tests-and-ci)
- [Project structure](#project-structure)
- [Limitations](#limitations)
- [What's next](#whats-next)

---

## Key results

**2024 season**

| Question | Answer |
|---|---|
| Where did tyres degrade fastest? | Las Vegas (179 ms per lap of tyre age, fuel-corrected) and China (154), medium compound |
| Which team was kindest to its tyres? | RB: −13.2 ms/lap relative to the field in dry races. Weakest: Alpine, +8.0 |
| Does track temperature drive tyre wear? | No: the coldest race (Las Vegas, 17 °C) had the highest degradation, and within a race there is no consistent effect |
| Does the undercut work? | In 43% of green-flag duels, gaining the attacker 2.6 s on average |
| How close was the season? | 7 different winners; half of the races were won by less than 7 s |

**2025 compared with 2024**

| Question | Answer |
|---|---|
| How did Hamilton do in his first Ferrari season? | Leclerc finished ahead in 20 of 24 races and was about 0.28 s per clean lap quicker in race pace |
| Is tyre management a stable team trait? | Mostly not: McLaren went from mid-field (+0.5) to the top (−9.2). Only the extremes held: Racing Bulls (formerly RB) near the top and Alpine last in both seasons |
| Did the undercut get easier? | No, harder: it worked in 37% of green-flag duels in 2025 (43% in 2024), gaining 1.9 s on average (2.6 s) |
| How close was the season? | 4 different winners (Verstappen 8, Norris 7, Piastri 7, Russell 2); median winning margin 5.8 s |
| How close was the title fight? | Three drivers within 13 race points: Norris 394, Verstappen 389, Piastri 381 (official results after penalties, sprints not included). Piastri led on race points from round 9 to round 19 |

The results match reality, e.g. Verstappen won Bahrain by 22.457 s and Imola by 0.725 s.

<table>
  <tr>
    <td><img src="docs/images/degradation_by_track.png" alt="Medium-compound tyre degradation by track"><br><sub>Medium-compound degradation by track</sub></td>
    <td><img src="docs/images/tyre_management_by_team.png" alt="Tyre management by team"><br><sub>Tyre management by team (blue = slower wear than the field)</sub></td>
  </tr>
  <tr>
    <td><img src="docs/images/undercut_success_by_team.png" alt="Undercut success rate by team"><br><sub>Undercut success rate by team (labels: successful / attempts)</sub></td>
    <td><img src="docs/images/winning_margins.png" alt="Winning margin in every race"><br><sub>Winning margin over P2 in every race</sub></td>
  </tr>
  <tr>
    <td><img src="docs/images/track_temp_vs_degradation.png" alt="Track temperature against tyre degradation"><br><sub>Track temperature against medium-compound degradation (dry races)</sub></td>
    <td><img src="docs/images/tyre_management_2024_vs_2025.png" alt="Tyre management by team, 2024 vs 2025"><br><sub>Tyre management by team, 2024 vs 2025</sub></td>
  </tr>
  <tr>
    <td><img src="docs/images/teammate_battles_2025.png" alt="Teammate battles in 2025"><br><sub>Teammate battles in 2025: race-pace gap and races finished ahead</sub></td>
    <td><img src="docs/images/title_fight_2025.png" alt="2025 title fight, cumulative race points"><br><sub>2025 title fight: cumulative race points</sub></td>
  </tr>
</table>

All charts with commentary: [`notebooks/f1_strategy_analysis.ipynb`](notebooks/f1_strategy_analysis.ipynb).

---

## Architecture

```mermaid
flowchart LR
    API["FastF1 API<br/>lap data, weather,<br/>Race Control messages"] --> E["extract.py<br/>load session + cache"]
    E --> T["transform.py<br/>cleaning, ms, flags"]
    T --> L["load.py<br/>UPSERT + etl_runs log"]
    L --> DB[("MySQL 8.0<br/>star schema")]
    DB --> V["sql/views.sql<br/>analytics views"]
    V --> Q["query.py<br/>sql/analysis queries"]
    V --> N["notebook<br/>charts"]
    CLI["main.py<br/>--year, --round N or all"] -.-> E
```

| Layer | Technology | Role |
|---|---|---|
| Source | FastF1 3.10 | Lap and sector times, tyres, positions, pit stops, track limits, weather, official results |
| ETL | Python 3.12, pandas | Cached extraction, cleaning, idempotent loading |
| Warehouse | MySQL 8.0 in Docker | Star schema, analytics views, run log |
| Analytics | SQL (CTEs, window functions), Jupyter, matplotlib | Degradation, weather, undercuts, time gaps, charts |
| Quality | pytest, ruff, GitHub Actions | 50 tests with no network or database, linter, CI on every PR |

---

## Data model

```mermaid
erDiagram
    dim_races ||--o{ fact_laps : "race_id"
    dim_drivers ||--o{ fact_laps : "driver_code"
    dim_teams ||--o{ fact_laps : "team_id"
    dim_compounds ||--o{ fact_laps : "compound_id"
    dim_races ||--o{ fact_weather : "race_id"
    dim_races ||--o{ fact_results : "race_id"
    dim_drivers ||--o{ fact_results : "driver_code"
    dim_races ||--o{ etl_runs : "race_id"

    fact_laps {
        bigint lap_id PK
        int race_id FK
        varchar driver_code FK
        int team_id FK
        int compound_id FK
        int lap_number
        int stint_number
        int tyre_life
        int lap_time_ms
        int position
        int lap_end_session_ms
        bool is_pit_in_lap
        bool is_deleted
        bool is_valid_pace_lap
    }
    fact_results {
        int race_id PK
        varchar driver_code PK
        int team_id FK
        int grid_position
        int finish_position
        varchar classified_position
        varchar status
        decimal points
        bool points_estimated
        int gap_to_winner_ms
    }
    fact_weather {
        int race_id PK
        int session_time_ms PK
        decimal air_temp_c
        decimal track_temp_c
        decimal humidity_pct
        bool is_raining
        decimal wind_speed_ms
    }
    dim_races {
        int race_id PK
        int season
        int round_number
        varchar grand_prix_name
        date race_date
    }
    dim_drivers {
        varchar driver_code PK
        varchar full_name
    }
    dim_teams {
        int team_id PK
        varchar team_name
    }
    dim_compounds {
        int compound_id PK
        varchar compound_name
    }
    etl_runs {
        int run_id PK
        int race_id
        varchar status
        int rows_loaded
    }
```

- **Fact table grain:** one lap by one driver in one race, unique on `(race_id, driver_code, lap_number)`.
- **`race_id` = year × 100 + round**, e.g. `202401`, a readable natural key.
- **Weather** (`fact_weather`): one sample about every minute of the session. `session_time_ms` uses the same session clock as `fact_laps.lap_end_session_ms`, so weather can be matched to laps and stints by time.
- Full schema: [`docker/init.sql`](docker/init.sql). Views: [`sql/views.sql`](sql/views.sql).

---

## Getting started

Requirements: Docker, Python 3.12.

```bash
git clone https://github.com/wiecuuu77/f1-telemetry-warehouse.git
cd f1-telemetry-warehouse
cp .env.example .env              # set passwords; optionally an F1 account (see below)
docker compose up -d              # MySQL 8.0 on port 3307; schema and views are created automatically
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Loading data:

```bash
python main.py --year 2024 --round 1      # one race
python main.py --year 2024 --round all    # every race of the season held so far
python main.py --year 2025 --round all
```

`--round all` skips races that already have a successful load in `etl_runs`; `--force` reloads everything. A failure in one race does not stop the others, and a summary is printed at the end. The first download of a season takes 10–20 minutes; later runs use the cache.

**F1 account (optional):** with `F1_USERNAME` / `F1_PASSWORD` in `.env`, FastF1 downloads Race Control messages, so laps deleted for track limits are flagged and excluded from pace analysis. Without an account the pipeline still works, just without that information.

Analyses and the notebook:

```bash
python query.py sql/analysis/02_tyre_management_by_team.sql
python query.py sql/analysis/05_race_gap_to_leader.sql --race 202407
pip install -r requirements-dev.txt && jupyter notebook notebooks/f1_strategy_analysis.ipynb
```

<details>
<summary>Updating an existing database after a schema change</summary>

`docker/init.sql` and `sql/views.sql` only run on the first start of an empty volume. An existing database is updated without losing data:

```bash
python query.py --apply docker/migrations/001_lap_position_and_pits.sql
python query.py --apply docker/migrations/002_weather.sql
python query.py --apply docker/migrations/003_results.sql
python query.py --apply sql/views.sql
python main.py --year 2024 --round all --force
```

`docker compose down -v` deletes the whole database; use it only to start from scratch.
</details>

---

## Analytics layer

**Views** ([`sql/views.sql`](sql/views.sql)):

| View | What it computes |
|---|---|
| `v_stint_degradation` | Tyre degradation per stint: slope of a linear regression of lap time on tyre age, computed in plain SQL from sums, plus a per-race fuel correction |
| `v_gap_to_leader` | Gap to the leader at the end of every lap (session-time difference) |
| `v_pit_stops` | Pit stops with position and time before the stop, and the compound change |
| `v_undercuts` | Undercut duels: gap before and after, time gained, success |
| `v_race_conditions` | Weather during the race (air and track temperature, share of samples with rain), share of laps on wet tyres and an `is_wet_race` flag |
| `v_driver_race_pace` | A driver's average pace per compound |

**Queries** ([`sql/analysis/`](sql/analysis/)), run with `query.py`:

| File | Question |
|---|---|
| `01_tyre_degradation_by_track.sql` | On which tracks do tyres degrade fastest? |
| `02_tyre_management_by_team.sql` | Which team manages its tyres best (relative to the field, window function)? |
| `03_undercut_attempts.sql` | The most effective undercuts of the season |
| `04_undercut_success_by_team.sql` | How often the undercut works, by team |
| `05_race_gap_to_leader.sql` | How a chosen race unfolded: gap to the leader every 10 laps |
| `06_season_winning_margins.sql` | Official winners, margin over P2, laps led, and the on-track winner where they differ |
| `07_track_temperature_vs_degradation.sql` | Does track temperature explain degradation? Correlation between races and within a race |
| `08_teammate_battles.sql` | Teammate battles: races finished ahead (official result) and average race-pace gap |
| `09_driver_standings.sql` | Drivers' standings from race results: points, wins, podiums, non-classifications, positions gained |
| `10_constructor_standings.sql` | Constructors' standings: points, wins, one-twos |

Every analysis returns a `season` column, so one query covers all loaded seasons.

<details>
<summary>How tyre degradation is computed</summary>

For each stint (at least 8 clean laps) the slope of a regression line of lap time against tyre age is computed:

`slope = (n·Σxy − Σx·Σy) / (n·Σx² − (Σx)²)`

The result is how many milliseconds slower each additional lap on that tyre is. MySQL has no regression function, so the formula is written directly over aggregates.

**Fuel correction.** During a stint the car burns fuel and gets lighter, which makes it faster and hides part of the tyre wear. Within a stint the lap number and the tyre age both grow by 1 each lap, so the two effects cannot be separated by regression. The view adds a fixed per-race fuel effect to the slope instead: about 110 kg of fuel spread over the race distance, at ~30 ms per kg.

`deg_ms_per_lap = deg_raw_ms_per_lap + 110 / race_laps × 30`

That is ~42 ms per lap in Monaco (78 laps) and ~75 ms in Spa (44 laps). Both the raw slope and the fuel effect are kept as separate columns.

![Degradation for a single stint](docs/images/stint_degradation_example.png)

<sub>Verstappen's second stint (hard tyre) in Bahrain 2024: +61 ms per lap of tyre age measured, +119 ms after the fuel correction.</sub>
</details>

---

## Design decisions and data quality

- **Idempotent loading.** `INSERT ... ON DUPLICATE KEY UPDATE` on the lap's unique key: re-running overwrites data without duplicates. Every run is logged in `etl_runs` as RUNNING / SUCCESS / FAILED, and the transaction is rolled back on error.
- **Team stored per lap, not per driver.** Drivers change teams, sometimes mid-season. In 2024 Bearman drove for Ferrari (round 2) and Haas (rounds 17 and 21), and the warehouse records both correctly.
- **Clean pace flag** (`is_valid_pace_lap`) excludes lap 1, pit in and out laps, laps under SC, VSC or yellow flags, laps without a time and laps deleted for track limits.
- **Outlier laps in degradation.** A single very slow lap could flip the slope of a whole stint (e.g. −3960 ms/lap). Laps more than 5% slower than the stint's best lap are dropped. This fix changed the team ranking (McLaren had been top with −27).
- **Fuel-corrected degradation.** Without the correction 26 of 57 race/compound averages were negative ("tyres getting faster"). After it 9 are left: wet or drying races (Canada, São Paulo), Qatar, Monaco and a −2 in Baku. The team ranking does not change, because it compares stints within the same race.
- **Wet races flagged from data, not by hand.** `v_race_conditions` marks a race as wet when at least 5% of laps were driven on intermediates or wets, or it rained in at least 10% of weather samples. That gives exactly the real wet races: Canada, Britain and São Paulo in 2024; Australia, Britain and Belgium in 2025. A first version used a 5% rain threshold and wrongly flagged Miami 2025 (rain in 5.6% of samples, nobody changed to wet tyres). The degradation chart and the team ranking skip these races. Without them the team ranking changes: RB moves to the top (−13.2) and Ferrari drops to third (−7.5).
- **Official results, checked against reality.** `fact_results` holds the classification after penalties: Belgium 2024 goes to Hamilton (Russell disqualified; `06` still shows him as the on-track winner), and Las Vegas 2025 shows both McLarens disqualified. For four 2025 races (Austria, Britain, Belgium, Singapore) the source has only the finishing order, with no status, points or laps. The transform fills the gaps from lap data: laps completed from `fact_laps`, classified if the driver covered at least 90% of the winner's distance (as in the regulations), points from the 25-18-15… table, marked with `points_estimated`. Both the finishing order and the retirements in those races match the real results. The first version left these races at 0 points, which put Verstappen ahead of Norris in 2025.
- **Undercut definition.** Only real duels count: the defender is at most 5 s ahead and pits 1–5 laps after the attacker. Gains above 30 s (a rival's slow stop or failure) are dropped as anomalies.
- **`None` instead of `NaN`.** All missing values become `None` before being written to MySQL. The tests caught that, under pandas 3, the time conversion returned `float` and `NaN` instead of `int` and `None`.

---

## Tests and CI

```bash
pip install -r requirements-dev.txt
ruff check .
pytest
```

- **41 tests** on synthetic FastF1-shaped data, with no network and no database, in under a second:
  - transform: every pace-flag rule on its own, time conversion, dimensions, index alignment, weather samples, official results (gaps, disqualifications, races without a source classification);
  - load against a fake MySQL connection: parameter count, key mapping, weather and result rows, sessions without weather, SUCCESS / FAILED, rollback;
  - CLI: `--round all`, skipping loaded races, `--force`, continuing after a failure;
  - SQL script splitting.
- **GitHub Actions** ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)): `ruff check` and `pytest` on Python 3.12 on every push to `main` and every PR.

---

## Project structure

```
├── main.py                       # ETL pipeline CLI (--year, --round N | all, --force)
├── query.py                      # runs SQL queries and scripts
├── src/
│   ├── extract.py                # loads sessions from FastF1 (cache, Race Control)
│   ├── transform.py              # cleaning, flags, dimension and fact tables
│   └── load.py                   # idempotent MySQL load + etl_runs
├── docker/
│   ├── init.sql                  # warehouse schema
│   └── migrations/               # updates for an existing database
├── sql/
│   ├── views.sql                 # analytics views
│   └── analysis/                 # queries 01–06
├── notebooks/
│   ├── f1_strategy_analysis.ipynb  # 2024 in detail + 2025 comparison
│   └── build_notebook.py         # generates the notebook
├── docs/images/                  # charts saved by the notebook
├── tests/                        # pytest: transform, load, CLI, SQL
├── docker-compose.yml            # MySQL 8.0 (port 3307)
└── .github/workflows/ci.yml      # lint + tests
```

Code comments and CLI messages are in Polish; the notebook and charts are in English.

---

## Limitations

- **The fuel correction is an estimate.** It assumes the same starting fuel and the same lap-time cost per kg for every car and track. Real values differ between cars and circuits, so the absolute numbers are approximate; comparisons within a race are not affected.
- **Weather is per race, not per corner.** FastF1 gives one weather station reading about every minute. A rain shower on one part of the track or local track temperature differences are not visible.
- **No sprint races.** Only the Sunday race is loaded, so points totals are about 30–40 lower than the official standings for the front-runners. The order of the 2025 top three still matches (Norris, Verstappen, Piastri).
- **Small undercut samples.** 6 to 16 attempts per team, so differences between teams are indicative only.
- **One season.** The warehouse is ready for more, but only 2024 is loaded.

---

## What's next

What I would still do here, most valuable first:

1. **Sprint races.** Load the sprint sessions (`session_type` in the race key or a separate `dim_sessions`) so points match the official standings and sprint pace can be compared with the race.
2. **Orchestration and scheduling.** Run the pipeline automatically after every race, e.g. a scheduled GitHub Actions workflow, Airflow or Dagster. Replace `print` with `logging` and alert on FAILED runs in `etl_runs`.
3. **SQL tests against a real database.** A MySQL service container in CI that loads the schema and a small dataset and checks the views, e.g. that `v_undercuts` finds a known undercut. Today the views are only checked by hand.
4. **A data model built for scale.** Partition `fact_laps` by season, add an optional telemetry table (speed, throttle, brake every few dozen ms), and consider DuckDB / Parquet for analysis with MySQL only for writes.
5. **An interactive dashboard.** Streamlit or Evidence on top of the SQL views: pick a race and driver, gap to the leader with hover tooltips, strategy comparison.
6. **Housekeeping.** Replace the deprecated `fastf1.Cache.enable_cache` with the new API, split direct dependencies out of the full `pip freeze`, and pin versions in `pyproject.toml`.
