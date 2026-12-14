-- Migracja dla bazy utworzonej przed dodaniem pozycji i pit stopów.
-- Nowe instalacje dostają te kolumny od razu z docker/init.sql.
-- Po migracji przeładuj dane: python main.py --year 2024 --round all --force

ALTER TABLE fact_laps
    ADD COLUMN position INT AFTER track_status,
    ADD COLUMN lap_end_session_ms INT AFTER position,
    ADD COLUMN is_pit_in_lap BOOLEAN NOT NULL DEFAULT FALSE AFTER lap_end_session_ms,
    ADD COLUMN is_pit_out_lap BOOLEAN NOT NULL DEFAULT FALSE AFTER is_pit_in_lap,
    ADD KEY idx_race_lap_position (race_id, lap_number, position);

-- Następnie wykonaj ponownie widoki: sql/views.sql
