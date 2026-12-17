-- Jak zdominowane były wyścigi? Oficjalny zwycięzca (po karach), przewaga nad P2
-- i liczba okrążeń, które zwycięzca prowadził.
-- on_track_winner: kto pierwszy minął metę; różni się od winner, gdy zwycięzcę
-- zdyskwalifikowano lub ukarano po wyścigu (np. Belgia 2024: Russell -> Hamilton).
-- Gdy źródło nie ma oficjalnej straty P2 (4 wyścigi 2025), bierzemy ją z czasu sesji na mecie.
WITH final_lap AS (
    SELECT race_id, MAX(lap_number) AS lap
    FROM v_gap_to_leader
    WHERE driver_code = leader_code
    GROUP BY race_id
),
on_track AS (
    SELECT g.race_id, g.driver_code AS on_track_winner
    FROM v_gap_to_leader g
    JOIN final_lap fl ON fl.race_id = g.race_id AND fl.lap = g.lap_number
    WHERE g.position = 1
)
SELECT
    r.season,
    r.round_number,
    r.grand_prix_name,
    w.driver_code AS winner,
    ROUND(COALESCE(p2.gap_to_winner_ms, p2_track.gap_to_leader_ms) / 1000, 3) AS margin_to_p2_s,
    (SELECT COUNT(*) FROM v_gap_to_leader l
      WHERE l.race_id = w.race_id AND l.driver_code = w.driver_code AND l.position = 1) AS laps_led,
    w.laps_completed AS race_laps,
    ot.on_track_winner
FROM fact_results w
JOIN dim_races r ON r.race_id = w.race_id
LEFT JOIN fact_results p2 ON p2.race_id = w.race_id AND p2.finish_position = 2
LEFT JOIN on_track ot ON ot.race_id = w.race_id
LEFT JOIN final_lap fl ON fl.race_id = w.race_id
LEFT JOIN v_gap_to_leader p2_track
  ON p2_track.race_id = w.race_id
 AND p2_track.driver_code = p2.driver_code
 AND p2_track.lap_number = fl.lap
WHERE w.finish_position = 1
ORDER BY r.season, r.round_number;
