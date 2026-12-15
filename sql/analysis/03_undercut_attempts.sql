-- Najskuteczniejsze undercuty sezonu (zjazdy przy zielonej fladze).
-- time_gained_s: o ile atakujący odrobił stratę dzięki wcześniejszemu zjazdowi.
-- Zysk ponad 30 s to zwykle problem obrońcy (wolny pit stop, awaria), nie undercut - pomijamy.
SELECT
    r.season,
    r.round_number,
    r.grand_prix_name,
    u.attacker,
    u.defender,
    u.attacker_pit_lap,
    u.defender_pit_lap,
    ROUND(u.gap_before_ms / 1000, 3) AS gap_before_s,
    ROUND(u.gap_after_ms / 1000, 3) AS gap_after_s,
    ROUND(u.time_gained_ms / 1000, 3) AS time_gained_s,
    u.undercut_successful
FROM v_undercuts u
JOIN dim_races r ON r.race_id = u.race_id
WHERE u.green_flag_stops = TRUE
  AND ABS(u.time_gained_ms) <= 30000
ORDER BY u.time_gained_ms DESC
LIMIT 25;
