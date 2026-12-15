-- Czy temperatura toru tłumaczy degradację opon?
-- Dla każdego stintu w suchym wyścigu: średnia temperatura toru z fact_weather w czasie
-- trwania stintu. Dla każdej mieszanki dwie korelacje Pearsona i nachylenie regresji:
--   between_races: surowe wartości, czyli tory i temperatury razem;
--   within_race:   odchylenia od średniej w tym samym wyścigu i na tej samej mieszance,
--                  czyli wpływ samej temperatury przy tym samym torze.
WITH stint_temp AS (
    SELECT
        s.race_id,
        s.season,
        s.compound_name,
        s.deg_ms_per_lap AS deg,
        AVG(w.track_temp_c) AS temp
    FROM v_stint_degradation s
    JOIN v_race_conditions rc
      ON rc.race_id = s.race_id
     AND rc.is_wet_race = FALSE
    JOIN fact_weather w
      ON w.race_id = s.race_id
     AND w.session_time_ms BETWEEN s.stint_start_ms AND s.stint_end_ms
    WHERE s.compound_name IN ('SOFT', 'MEDIUM', 'HARD')
    GROUP BY s.race_id, s.season, s.driver_code, s.stint_number, s.compound_name, s.deg_ms_per_lap
),
centered AS (
    SELECT
        season,
        compound_name,
        temp,
        deg,
        temp - AVG(temp) OVER (PARTITION BY race_id, compound_name) AS temp_dev,
        deg - AVG(deg) OVER (PARTITION BY race_id, compound_name) AS deg_dev
    FROM stint_temp
)
SELECT
    season,
    compound_name,
    COUNT(*) AS stints,
    ROUND(AVG(temp), 1) AS avg_track_temp_c,
    ROUND(
        (COUNT(*) * SUM(temp * deg) - SUM(temp) * SUM(deg))
        / SQRT(
            (COUNT(*) * SUM(temp * temp) - SUM(temp) * SUM(temp))
            * (COUNT(*) * SUM(deg * deg) - SUM(deg) * SUM(deg))
        ),
        2
    ) AS corr_between_races,
    ROUND(
        SUM(temp_dev * deg_dev) / SQRT(SUM(temp_dev * temp_dev) * SUM(deg_dev * deg_dev)),
        2
    ) AS corr_within_race,
    ROUND(SUM(temp_dev * deg_dev) / NULLIF(SUM(temp_dev * temp_dev), 0), 1)
        AS within_race_ms_per_lap_per_deg_c
FROM centered
GROUP BY season, compound_name
ORDER BY season, FIELD(compound_name, 'SOFT', 'MEDIUM', 'HARD');
