-- Który zespół najlepiej oszczędza opony?
-- Degradacja stintu porównana ze średnią dla tego samego wyścigu i mieszanki
-- (usuwa wpływ toru). Ujemna wartość = opony zużywają się wolniej niż u rywali.
WITH relative AS (
    SELECT
        team_name,
        deg_ms_per_lap
          - AVG(deg_ms_per_lap) OVER (PARTITION BY race_id, compound_name) AS deg_vs_field
    FROM v_stint_degradation
)
SELECT
    team_name,
    COUNT(*) AS stints,
    ROUND(AVG(deg_vs_field), 1) AS avg_deg_vs_field_ms_per_lap
FROM relative
GROUP BY team_name
ORDER BY avg_deg_vs_field_ms_per_lap;
