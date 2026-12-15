-- Pojedynki z partnerem z zespołu: kto kończył wyżej i kto miał lepsze tempo wyścigowe.
-- Para to dwóch kierowców tego samego zespołu w tym samym wyścigu (zmiany składu
-- w trakcie sezonu, np. Lawson / Tsunoda w 2025, liczą się osobno).
--   finished_ahead: więcej przejechanych okrążeń albo lepsza pozycja na ostatnim okrążeniu
--                   (kolejność na torze, bez kar po wyścigu);
--   avg_pace_gap_s: średnia różnica średniego czasu czystego okrążenia w wyścigu,
--                   tylko gdy obaj mieli co najmniej 10 czystych okrążeń; ujemna = szybszy.
-- Tempo zależy też od strategii (mieszanki, długość stintów), więc to przybliżenie.
WITH driver_race AS (
    SELECT
        f.race_id,
        f.team_id,
        f.driver_code,
        MAX(f.lap_number) AS laps_completed,
        AVG(CASE WHEN f.is_valid_pace_lap THEN f.lap_time_ms END) AS avg_pace_ms,
        SUM(f.is_valid_pace_lap) AS pace_laps
    FROM fact_laps f
    GROUP BY f.race_id, f.team_id, f.driver_code
),
with_position AS (
    SELECT
        dr.*,
        last_lap.position AS final_position
    FROM driver_race dr
    LEFT JOIN fact_laps last_lap
      ON last_lap.race_id = dr.race_id
     AND last_lap.driver_code = dr.driver_code
     AND last_lap.lap_number = dr.laps_completed
),
pairs AS (
    SELECT
        a.race_id,
        a.team_id,
        a.driver_code,
        b.driver_code AS teammate,
        (a.laps_completed > b.laps_completed
          OR (a.laps_completed = b.laps_completed AND a.final_position < b.final_position)
        ) AS finished_ahead,
        CASE WHEN a.pace_laps >= 10 AND b.pace_laps >= 10
             THEN a.avg_pace_ms - b.avg_pace_ms END AS pace_gap_ms
    FROM with_position a
    JOIN with_position b
      ON b.race_id = a.race_id
     AND b.team_id = a.team_id
     AND b.driver_code <> a.driver_code
)
SELECT
    r.season,
    t.team_name,
    p.driver_code,
    p.teammate,
    COUNT(*) AS races,
    SUM(p.finished_ahead) AS finished_ahead,
    COUNT(p.pace_gap_ms) AS pace_races,
    ROUND(AVG(p.pace_gap_ms) / 1000, 3) AS avg_pace_gap_s
FROM pairs p
JOIN dim_races r ON r.race_id = p.race_id
JOIN dim_teams t ON t.team_id = p.team_id
GROUP BY r.season, t.team_name, p.driver_code, p.teammate
ORDER BY r.season, t.team_name, races DESC, p.driver_code;
