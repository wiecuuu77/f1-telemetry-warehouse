-- Migracja dla bazy utworzonej przed dodaniem pogody.
-- Nowe instalacje dostają tę tabelę od razu z docker/init.sql.
-- Wykonanie: python query.py docker/migrations/002_weather.sql --apply
-- Potem: python query.py sql/views.sql --apply
--        python main.py --year 2024 --round all --force   (ładuje pogodę)

-- Pogoda w trakcie sesji: próbka mniej więcej co minutę (FastF1 weather_data).
-- session_time_ms to ten sam zegar sesji co fact_laps.lap_end_session_ms,
-- więc pogodę można dopasować do okrążeń i stintów po czasie.
CREATE TABLE IF NOT EXISTS fact_weather (
    race_id INT NOT NULL,
    session_time_ms INT NOT NULL,
    air_temp_c DECIMAL(4,1),
    track_temp_c DECIMAL(4,1),
    humidity_pct DECIMAL(4,1),
    pressure_mbar DECIMAL(5,1),
    is_raining BOOLEAN NOT NULL DEFAULT FALSE,
    wind_speed_ms DECIMAL(4,1),
    wind_direction_deg SMALLINT,
    PRIMARY KEY (race_id, session_time_ms),
    FOREIGN KEY (race_id) REFERENCES dim_races(race_id)
);
