-- Klasyfikacja konstruktorów z oficjalnych wyników wyścigów (bez punktów ze sprintów).
-- one_twos: wyścigi, w których zespół zajął dwa pierwsze miejsca.
WITH per_race AS (
    SELECT
        f.race_id,
        f.team_id,
        SUM(f.points) AS points,
        SUM(f.finish_position = 1) AS wins,
        SUM(f.finish_position <= 2) = 2 AS one_two
    FROM fact_results f
    GROUP BY f.race_id, f.team_id
)
SELECT
    r.season,
    RANK() OVER (PARTITION BY r.season ORDER BY SUM(p.points) DESC) AS rank_in_season,
    t.team_name,
    SUM(p.points) AS race_points,
    SUM(p.wins) AS wins,
    SUM(p.one_two) AS one_twos
FROM per_race p
JOIN dim_races r ON r.race_id = p.race_id
JOIN dim_teams t ON t.team_id = p.team_id
GROUP BY r.season, t.team_name
ORDER BY r.season, rank_in_season;
