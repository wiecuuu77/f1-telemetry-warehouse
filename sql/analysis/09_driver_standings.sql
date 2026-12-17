-- Klasyfikacja kierowców z oficjalnych wyników wyścigów (fact_results).
-- Tylko niedzielne wyścigi: punkty ze sprintów nie są w hurtowni, więc sumy są niższe
-- od oficjalnych tam, gdzie kierowca punktował w sprincie.
-- avg_positions_gained: średnio o ile miejsc wyżej niż na starcie (start z alei = 20);
-- tylko wyścigi z ukończeniem i znanym polem startowym (źródło nie ma go dla 4 wyścigów 2025).
SELECT
    r.season,
    RANK() OVER (PARTITION BY r.season ORDER BY SUM(f.points) DESC) AS rank_in_season,
    f.driver_code,
    GROUP_CONCAT(DISTINCT t.team_name ORDER BY t.team_name SEPARATOR ' / ') AS teams,
    COUNT(*) AS races,
    SUM(f.points) AS race_points,
    SUM(f.finish_position = 1) AS wins,
    SUM(f.finish_position <= 3) AS podiums,
    SUM(NOT f.is_classified) AS not_classified,
    ROUND(AVG(
        CASE WHEN f.is_classified AND f.grid_position IS NOT NULL
             THEN COALESCE(NULLIF(f.grid_position, 0), 20) - f.finish_position END
    ), 1) AS avg_positions_gained
FROM fact_results f
JOIN dim_races r ON r.race_id = f.race_id
LEFT JOIN dim_teams t ON t.team_id = f.team_id
GROUP BY r.season, f.driver_code
ORDER BY r.season, rank_in_season;
