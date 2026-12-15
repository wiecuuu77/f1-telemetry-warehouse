-- Na których torach opony zużywają się najszybciej?
-- Średnia degradacja (ms na okrążenie opony) dla każdego wyścigu i mieszanki,
-- z co najmniej 3 stintów. Wartości są skorygowane o spalanie paliwa (patrz v_stint_degradation).
-- is_wet_race i średnia temperatura toru z v_race_conditions.
SELECT
    s.season,
    s.round_number,
    s.grand_prix_name,
    s.compound_name,
    COUNT(*) AS stints,
    ROUND(AVG(s.pace_laps), 1) AS avg_stint_laps,
    ROUND(AVG(s.deg_ms_per_lap)) AS avg_deg_ms_per_lap,
    rc.avg_track_temp_c,
    rc.is_wet_race
FROM v_stint_degradation s
JOIN v_race_conditions rc ON rc.race_id = s.race_id
GROUP BY s.season, s.round_number, s.grand_prix_name, s.compound_name,
         rc.avg_track_temp_c, rc.is_wet_race
HAVING COUNT(*) >= 3
ORDER BY s.season, avg_deg_ms_per_lap DESC;
