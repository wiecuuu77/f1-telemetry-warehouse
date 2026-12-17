-- Migracja dla bazy utworzonej przed dodaniem oficjalnych wyników.
-- Nowe instalacje dostają tę tabelę od razu z docker/init.sql.
-- Wykonanie: python query.py --apply docker/migrations/003_results.sql
-- Potem: python query.py --apply sql/views.sql
--        python main.py --year 2024 --round all --force   (i tak samo dla 2025)

-- Oficjalne wyniki wyścigu (FastF1 session.results), po karach i dyskwalifikacjach.
-- finish_position: oficjalne miejsce (1..20, także dla nieklasyfikowanych);
-- classified_position: "1".."20" albo kod: R = nie ukończył, D = dyskwalifikacja,
-- E = wykluczony, W = wycofany, F = nie zakwalifikował się, N = nieklasyfikowany.
-- points_estimated: źródło nie podało punktów dla wyścigu, wyliczone z tabeli 25-18-...-1.
CREATE TABLE IF NOT EXISTS fact_results (
    race_id INT NOT NULL,
    driver_code VARCHAR(3) NOT NULL,
    team_id INT,
    grid_position INT,
    finish_position INT,
    classified_position VARCHAR(2),
    is_classified BOOLEAN NOT NULL DEFAULT FALSE,
    status VARCHAR(50),
    points DECIMAL(4,1) NOT NULL DEFAULT 0,
    points_estimated BOOLEAN NOT NULL DEFAULT FALSE,
    laps_completed INT,
    gap_to_winner_ms INT,
    PRIMARY KEY (race_id, driver_code),
    FOREIGN KEY (race_id) REFERENCES dim_races(race_id),
    FOREIGN KEY (driver_code) REFERENCES dim_drivers(driver_code),
    FOREIGN KEY (team_id) REFERENCES dim_teams(team_id)
);
