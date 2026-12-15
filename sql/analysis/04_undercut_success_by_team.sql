-- Jak często undercut działa? Próby (zielona flaga) według zespołu atakującego.
-- Zysk/strata ponad 30 s (wolny pit stop, awaria) pomijana jako anomalia.
SELECT
    r.season,
    t.team_name,
    COUNT(*) AS attempts,
    SUM(u.undercut_successful) AS successful,
    ROUND(100 * AVG(u.undercut_successful)) AS success_pct,
    ROUND(AVG(u.time_gained_ms) / 1000, 2) AS avg_time_gained_s
FROM v_undercuts u
JOIN fact_laps f
  ON f.race_id = u.race_id
 AND f.driver_code = u.attacker
 AND f.lap_number = u.attacker_pit_lap
JOIN dim_teams t ON t.team_id = f.team_id
JOIN dim_races r ON r.race_id = u.race_id
WHERE u.green_flag_stops = TRUE
  AND ABS(u.time_gained_ms) <= 30000
GROUP BY r.season, t.team_name
ORDER BY r.season, success_pct DESC, attempts DESC;
