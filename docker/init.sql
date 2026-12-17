CREATE DATABASE IF NOT EXISTS f1_warehouse;
USE f1_warehouse;


CREATE TABLE IF NOT EXISTS dim_races (
    race_id INT PRIMARY KEY,
    season INT NOT NULL,
    round_number INT NOT NULL,
    grand_prix_name VARCHAR(100) NOT NULL,
    circuit_name VARCHAR(100) NOT NULL,
    race_date DATE NOT NULL
);


-- Kierowca bez zespołu: zespół zmienia się między sezonami,
-- więc jest zapisywany per okrążenie w fact_laps (team_id).
CREATE TABLE IF NOT EXISTS dim_drivers (
    driver_code VARCHAR(3) PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL
);


CREATE TABLE IF NOT EXISTS dim_teams (
    team_id INT AUTO_INCREMENT PRIMARY KEY,
    team_name VARCHAR(100) NOT NULL UNIQUE
);


CREATE TABLE IF NOT EXISTS dim_compounds (
    compound_id INT AUTO_INCREMENT PRIMARY KEY,
    compound_name VARCHAR(20) NOT NULL UNIQUE
);


CREATE TABLE IF NOT EXISTS fact_laps (
    lap_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    race_id INT NOT NULL,
    driver_code VARCHAR(3) NOT NULL,
    team_id INT,
    compound_id INT,
    lap_number INT NOT NULL,
    stint_number INT,
    tyre_life INT,
    lap_time_ms INT,
    sector1_ms INT,
    sector2_ms INT,
    sector3_ms INT,
    speed_trap_kmh DECIMAL(5, 2),
    track_status VARCHAR(10),
    position INT,
    lap_end_session_ms INT,
    is_pit_in_lap BOOLEAN NOT NULL DEFAULT FALSE,
    is_pit_out_lap BOOLEAN NOT NULL DEFAULT FALSE,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    is_valid_pace_lap BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_laps_race FOREIGN KEY (race_id) REFERENCES dim_races(race_id),
    CONSTRAINT fk_laps_driver FOREIGN KEY (driver_code) REFERENCES dim_drivers(driver_code),
    CONSTRAINT fk_laps_team FOREIGN KEY (team_id) REFERENCES dim_teams(team_id),
    CONSTRAINT fk_laps_compound FOREIGN KEY (compound_id) REFERENCES dim_compounds(compound_id),
    UNIQUE KEY uq_race_driver_lap (race_id, driver_code, lap_number),
    KEY idx_race_lap_position (race_id, lap_number, position)
);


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

CREATE TABLE IF NOT EXISTS etl_runs (
    run_id INT AUTO_INCREMENT PRIMARY KEY,
    race_id INT NOT NULL,
    started_at DATETIME NOT NULL,
    finished_at DATETIME,
    rows_loaded INT DEFAULT 0,
    status ENUM('RUNNING', 'SUCCESS', 'FAILED') NOT NULL
);

-- Widoki analityczne: sql/views.sql (montowany jako 02_views.sql)
