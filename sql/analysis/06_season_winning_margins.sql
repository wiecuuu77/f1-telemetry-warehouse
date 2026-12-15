-- Jak zdominowane były wyścigi? Zwycięzca, przewaga nad P2 na mecie
-- i liczba okrążeń, które zwycięzca prowadził.
WITH final_lap AS (
    SELECT race_id, MAX(lap_number) AS lap
    FROM v_gap_to_leader
    WHERE driver_code = leader_code
    GROUP BY race_id
),
winner AS (
    SELECT g.race_id, g.driver_code AS winner
    FROM v_gap_to_leader g
    JOIN final_lap fl ON fl.race_id = g.race_id AND fl.lap = g.lap_number
    WHERE g.position = 1
)
SELECT
    r.season,
    r.round_number,
    r.grand_prix_name,
    w.winner,
    ROUND(p2.gap_to_leader_ms / 1000, 3) AS margin_to_p2_s,
    (SELECT COUNT(*) FROM v_gap_to_leader l
      WHERE l.race_id = w.race_id AND l.driver_code = w.winner AND l.position = 1) AS laps_led,
    fl.lap AS race_laps
FROM winner w
JOIN final_lap fl ON fl.race_id = w.race_id
JOIN dim_races r ON r.race_id = w.race_id
LEFT JOIN v_gap_to_leader p2
  ON p2.race_id = w.race_id AND p2.lap_number = fl.lap AND p2.position = 2
ORDER BY r.season, r.round_number;
