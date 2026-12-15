-- Widoki analityczne hurtowni.
-- Idempotentne (CREATE OR REPLACE): można je wykonać ponownie na istniejącej bazie.
-- Przy pierwszym starcie kontenera wykonują się automatycznie (02_views.sql).


-- Średnie tempo kierowcy na danej mieszance (tylko czyste okrążenia).
CREATE OR REPLACE VIEW v_driver_race_pace AS
SELECT
    r.season,
    r.grand_prix_name,
    d.driver_code,
    t.team_name,
    c.compound_name,
    COUNT(f.lap_id) AS clean_laps,
    ROUND(AVG(f.lap_time_ms) / 1000, 3) AS avg_lap_time_sec
FROM fact_laps f
JOIN dim_races r ON f.race_id = r.race_id
JOIN dim_drivers d ON f.driver_code = d.driver_code
LEFT JOIN dim_teams t ON f.team_id = t.team_id
LEFT JOIN dim_compounds c ON f.compound_id = c.compound_id
WHERE f.is_valid_pace_lap = TRUE
GROUP BY r.season, r.grand_prix_name, d.driver_code, t.team_name, c.compound_name;


-- Degradacja opon na stincie: nachylenie prostej regresji czasu okrążenia
-- względem wieku opony (ms na każde kolejne okrążenie opony).
-- Pomija okrążenia wolniejsze o ponad 5% od najszybszego w stincie (ruch, błędy,
-- pojedyncze wolne okrążenia), bo jedno takie okrążenie potrafi odwrócić nachylenie.
--
-- Korekta paliwowa: w trakcie stintu bolid spala paliwo i robi się szybszy, co
-- maskuje zużycie opony. Przyjmujemy ok. 110 kg paliwa na start i 30 ms straty
-- na każdy kg, więc efekt paliwa na okrążenie = 110 / liczba okrążeń wyścigu * 30 ms
-- (Monako ~42 ms, Spa ~75 ms). W stincie numer okrążenia i wiek opony rosną razem
-- o 1, więc nie da się ich rozdzielić regresją; poprawka to przesunięcie nachylenia:
--   deg_ms_per_lap = deg_raw_ms_per_lap + fuel_effect_ms_per_lap
-- Wartość ujemna po korekcie oznacza zwykle przesychający tor lub zmianę warunków.
CREATE OR REPLACE VIEW v_stint_degradation AS
WITH race_fuel AS (
    SELECT
        race_id,
        110 / MAX(lap_number) * 30 AS fuel_effect_ms_per_lap
    FROM fact_laps
    GROUP BY race_id
),
pace AS (
    SELECT
        f.*,
        MIN(f.lap_time_ms) OVER (
            PARTITION BY f.race_id, f.driver_code, f.stint_number
        ) AS stint_best_ms
    FROM fact_laps f
    WHERE f.is_valid_pace_lap = TRUE
      AND f.tyre_life IS NOT NULL
      AND f.stint_number IS NOT NULL
),
stints AS (
    SELECT
        f.race_id,
        f.driver_code,
        f.team_id,
        f.compound_id,
        f.stint_number,
        COUNT(*) AS pace_laps,
        MIN(f.tyre_life) AS tyre_life_start,
        MAX(f.tyre_life) AS tyre_life_end,
        AVG(f.lap_time_ms) AS avg_lap_time_ms,
        MIN(f.lap_end_session_ms) AS stint_start_ms,
        MAX(f.lap_end_session_ms) AS stint_end_ms,
        (COUNT(*) * SUM(f.tyre_life * f.lap_time_ms) - SUM(f.tyre_life) * SUM(f.lap_time_ms))
        / NULLIF(COUNT(*) * SUM(f.tyre_life * f.tyre_life) - SUM(f.tyre_life) * SUM(f.tyre_life), 0)
          AS raw_slope_ms
    FROM pace f
    WHERE f.lap_time_ms <= f.stint_best_ms * 1.05
    GROUP BY f.race_id, f.driver_code, f.team_id, f.compound_id, f.stint_number
    HAVING COUNT(*) >= 8
)
SELECT
    s.race_id,
    r.season,
    r.round_number,
    r.grand_prix_name,
    s.driver_code,
    t.team_name,
    c.compound_name,
    s.stint_number,
    s.pace_laps,
    s.tyre_life_start,
    s.tyre_life_end,
    ROUND(s.avg_lap_time_ms / 1000, 3) AS avg_lap_time_sec,
    s.stint_start_ms,
    s.stint_end_ms,
    ROUND(s.raw_slope_ms, 1) AS deg_raw_ms_per_lap,
    ROUND(rf.fuel_effect_ms_per_lap, 1) AS fuel_effect_ms_per_lap,
    ROUND(s.raw_slope_ms + rf.fuel_effect_ms_per_lap, 1) AS deg_ms_per_lap
FROM stints s
JOIN race_fuel rf ON s.race_id = rf.race_id
JOIN dim_races r ON s.race_id = r.race_id
LEFT JOIN dim_teams t ON s.team_id = t.team_id
LEFT JOIN dim_compounds c ON s.compound_id = c.compound_id;


-- Warunki w trakcie wyścigu: pogoda z fact_weather w oknie od końca 1. okrążenia
-- do końca ostatniego okrążenia oraz udział okrążeń na oponach deszczowych.
-- is_wet_race: co najmniej 5% okrążeń przejechano na INTERMEDIATE / WET albo padało
-- w co najmniej 10% próbek. Sam krótki deszcz bez zmiany opon (Miami 2025: 5,6% próbek)
-- nie wystarcza. Takie wyścigi zaburzają degradację opon.
CREATE OR REPLACE VIEW v_race_conditions AS
WITH race_window AS (
    SELECT
        f.race_id,
        MIN(f.lap_end_session_ms) AS start_ms,
        MAX(f.lap_end_session_ms) AS end_ms,
        AVG(c.compound_name IN ('INTERMEDIATE', 'WET')) AS wet_tyre_share
    FROM fact_laps f
    LEFT JOIN dim_compounds c ON f.compound_id = c.compound_id
    GROUP BY f.race_id
),
race_weather AS (
    SELECT
        w.race_id,
        COUNT(*) AS weather_samples,
        AVG(w.air_temp_c) AS avg_air_temp_c,
        AVG(w.track_temp_c) AS avg_track_temp_c,
        MIN(w.track_temp_c) AS min_track_temp_c,
        MAX(w.track_temp_c) AS max_track_temp_c,
        AVG(w.is_raining) AS rain_share
    FROM fact_weather w
    JOIN race_window rw
      ON w.race_id = rw.race_id
     AND w.session_time_ms BETWEEN rw.start_ms AND rw.end_ms
    GROUP BY w.race_id
)
SELECT
    r.race_id,
    r.season,
    r.round_number,
    r.grand_prix_name,
    rw2.weather_samples,
    ROUND(rw2.avg_air_temp_c, 1) AS avg_air_temp_c,
    ROUND(rw2.avg_track_temp_c, 1) AS avg_track_temp_c,
    rw2.min_track_temp_c,
    rw2.max_track_temp_c,
    ROUND(100 * rw2.rain_share, 1) AS rain_samples_pct,
    ROUND(100 * rw.wet_tyre_share, 1) AS wet_tyre_laps_pct,
    (rw.wet_tyre_share >= 0.05 OR COALESCE(rw2.rain_share, 0) >= 0.10) AS is_wet_race
FROM dim_races r
JOIN race_window rw ON r.race_id = rw.race_id
LEFT JOIN race_weather rw2 ON r.race_id = rw2.race_id;


-- Strata do lidera na końcu każdego okrążenia (różnica czasu sesji).
-- Dla zdublowanych kierowców porównywane jest to samo okrążenie, więc strata > 1 okrążenia.
CREATE OR REPLACE VIEW v_gap_to_leader AS
SELECT
    f.race_id,
    f.lap_number,
    f.driver_code,
    f.position,
    leader.driver_code AS leader_code,
    f.lap_end_session_ms - leader.lap_end_session_ms AS gap_to_leader_ms
FROM fact_laps f
JOIN fact_laps leader
  ON leader.race_id = f.race_id
 AND leader.lap_number = f.lap_number
 AND leader.position = 1
WHERE f.lap_end_session_ms IS NOT NULL
  AND leader.lap_end_session_ms IS NOT NULL;


-- Pit stopy: okrążenie zjazdu, pozycja i czas sesji okrążenie wcześniej, zmiana mieszanki.
-- Zjazdy kończące wyścig (brak kolejnego okrążenia) są pomijane.
CREATE OR REPLACE VIEW v_pit_stops AS
SELECT
    f.race_id,
    f.driver_code,
    f.lap_number AS pit_lap,
    f.track_status AS pit_lap_track_status,
    prev.position AS position_before,
    prev.lap_end_session_ms AS session_ms_before,
    c_old.compound_name AS compound_before,
    c_new.compound_name AS compound_after
FROM fact_laps f
JOIN fact_laps prev
  ON prev.race_id = f.race_id
 AND prev.driver_code = f.driver_code
 AND prev.lap_number = f.lap_number - 1
JOIN fact_laps nxt
  ON nxt.race_id = f.race_id
 AND nxt.driver_code = f.driver_code
 AND nxt.lap_number = f.lap_number + 1
LEFT JOIN dim_compounds c_old ON f.compound_id = c_old.compound_id
LEFT JOIN dim_compounds c_new ON nxt.compound_id = c_new.compound_id
WHERE f.is_pit_in_lap = TRUE;


-- Próby undercutu: atakujący zjeżdża wcześniej niż kierowca bezpośrednio przed nim,
-- a ten zjeżdża 1-5 okrążeń później. Strata porównywana jest okrążenie przed zjazdem
-- atakującego i na końcu okrążenia wyjazdowego obrońcy (obaj na nowych oponach).
-- Liczą się tylko realne pojedynki: obrońca najwyżej 5 s przed atakującym.
-- gap_*_ms > 0: atakujący z tyłu; undercut_successful = atakujący wyszedł przed obrońcę.
CREATE OR REPLACE VIEW v_undercuts AS
SELECT
    a.race_id,
    a.driver_code AS attacker,
    d.driver_code AS defender,
    a.pit_lap AS attacker_pit_lap,
    d.pit_lap AS defender_pit_lap,
    a.position_before AS attacker_position_before,
    a.compound_after AS attacker_new_compound,
    d.compound_after AS defender_new_compound,
    (a.pit_lap_track_status = '1' AND d.pit_lap_track_status = '1') AS green_flag_stops,
    a.session_ms_before - d_before.lap_end_session_ms AS gap_before_ms,
    a_after.lap_end_session_ms - d_after.lap_end_session_ms AS gap_after_ms,
    (a.session_ms_before - d_before.lap_end_session_ms)
      - (a_after.lap_end_session_ms - d_after.lap_end_session_ms) AS time_gained_ms,
    (a_after.lap_end_session_ms < d_after.lap_end_session_ms) AS undercut_successful
FROM v_pit_stops a
JOIN fact_laps d_before
  ON d_before.race_id = a.race_id
 AND d_before.lap_number = a.pit_lap - 1
 AND d_before.position = a.position_before - 1
JOIN v_pit_stops d
  ON d.race_id = a.race_id
 AND d.driver_code = d_before.driver_code
 AND d.pit_lap BETWEEN a.pit_lap + 1 AND a.pit_lap + 5
JOIN fact_laps a_after
  ON a_after.race_id = a.race_id
 AND a_after.driver_code = a.driver_code
 AND a_after.lap_number = d.pit_lap + 1
JOIN fact_laps d_after
  ON d_after.race_id = a.race_id
 AND d_after.driver_code = d.driver_code
 AND d_after.lap_number = d.pit_lap + 1
WHERE a.position_before > 1
  AND a.session_ms_before - d_before.lap_end_session_ms <= 5000
  AND NOT EXISTS (
      SELECT 1 FROM fact_laps a2
      WHERE a2.race_id = a.race_id
        AND a2.driver_code = a.driver_code
        AND a2.is_pit_in_lap = TRUE
        AND a2.lap_number > a.pit_lap
        AND a2.lap_number <= d.pit_lap + 1
  );
