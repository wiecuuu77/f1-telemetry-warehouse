-- Na których torach opony zużywają się najszybciej?
-- Średnia degradacja (ms na okrążenie opony) dla każdego wyścigu i mieszanki,
-- z co najmniej 3 stintów. Wartości są skorygowane o spalanie paliwa (patrz v_stint_degradation).
SELECT
    round_number,
    grand_prix_name,
    compound_name,
    COUNT(*) AS stints,
    ROUND(AVG(pace_laps), 1) AS avg_stint_laps,
    ROUND(AVG(deg_ms_per_lap)) AS avg_deg_ms_per_lap
FROM v_stint_degradation
GROUP BY round_number, grand_prix_name, compound_name
HAVING COUNT(*) >= 3
ORDER BY avg_deg_ms_per_lap DESC;
