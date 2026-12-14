-- Przebieg jednego wyścigu: strata do lidera (s) co 10 okrążeń i na mecie.
-- Wyścig wybierasz przez --race, np. python query.py ... --race 202401
WITH race AS (
    SELECT COALESCE(@race_id, (SELECT MIN(race_id) FROM dim_races)) AS race_id
),
final_lap AS (
    SELECT g.race_id, MAX(g.lap_number) AS lap
    FROM v_gap_to_leader g JOIN race USING (race_id)
    WHERE g.driver_code = g.leader_code
    GROUP BY g.race_id
)
SELECT
    g.driver_code,
    MAX(CASE WHEN g.lap_number = fl.lap THEN g.position END) AS finish_position,
    ROUND(MAX(CASE WHEN g.lap_number = 10 THEN g.gap_to_leader_ms END) / 1000, 1) AS lap_10,
    ROUND(MAX(CASE WHEN g.lap_number = 20 THEN g.gap_to_leader_ms END) / 1000, 1) AS lap_20,
    ROUND(MAX(CASE WHEN g.lap_number = 30 THEN g.gap_to_leader_ms END) / 1000, 1) AS lap_30,
    ROUND(MAX(CASE WHEN g.lap_number = 40 THEN g.gap_to_leader_ms END) / 1000, 1) AS lap_40,
    ROUND(MAX(CASE WHEN g.lap_number = fl.lap THEN g.gap_to_leader_ms END) / 1000, 1) AS finish
FROM v_gap_to_leader g
JOIN final_lap fl ON fl.race_id = g.race_id
GROUP BY g.driver_code
HAVING finish_position IS NOT NULL
ORDER BY finish_position;
