-- Który zespół najlepiej oszczędza opony?
-- Degradacja stintu porównana ze średnią dla tego samego wyścigu i mieszanki
-- (usuwa wpływ toru). Ujemna wartość = opony zużywają się wolniej niż u rywali.
-- Pomija mokre wyścigi (v_race_conditions.is_wet_race): przesychający tor to szum.
WITH relative AS (
    SELECT
        season,
        team_name,
        deg_ms_per_lap
          - AVG(deg_ms_per_lap) OVER (PARTITION BY race_id, compound_name) AS deg_vs_field
    FROM v_stint_degradation
    WHERE race_id NOT IN (SELECT race_id FROM v_race_conditions WHERE is_wet_race)
)
SELECT
    season,
    team_name,
    COUNT(*) AS stints,
    ROUND(AVG(deg_vs_field), 1) AS avg_deg_vs_field_ms_per_lap
FROM relative
GROUP BY season, team_name
ORDER BY season, avg_deg_vs_field_ms_per_lap;
