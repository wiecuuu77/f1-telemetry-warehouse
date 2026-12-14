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
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    is_valid_pace_lap BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_laps_race FOREIGN KEY (race_id) REFERENCES dim_races(race_id),
    CONSTRAINT fk_laps_driver FOREIGN KEY (driver_code) REFERENCES dim_drivers(driver_code),
    CONSTRAINT fk_laps_team FOREIGN KEY (team_id) REFERENCES dim_teams(team_id),
    CONSTRAINT fk_laps_compound FOREIGN KEY (compound_id) REFERENCES dim_compounds(compound_id),
    UNIQUE KEY uq_race_driver_lap (race_id, driver_code, lap_number)
);


CREATE TABLE IF NOT EXISTS etl_runs (
    run_id INT AUTO_INCREMENT PRIMARY KEY,
    race_id INT NOT NULL,
    started_at DATETIME NOT NULL,
    finished_at DATETIME,
    rows_loaded INT DEFAULT 0,
    status ENUM('RUNNING', 'SUCCESS', 'FAILED') NOT NULL
);


CREATE OR REPLACE VIEW v_driver_race_pace AS
SELECT
    r.season,
    r.grand_prix_name,
    d.driver_code,
    t.team_name,
    c.compound_name,
    COUNT(f.lap_id) AS clean_laps,
    ROUND(AVG(f.lap_time_ms) / 1000, 3) AS avg_lap_time_sec
FROM fact_laps f
JOIN dim_races r ON f.race_id = r.race_id
JOIN dim_drivers d ON f.driver_code = d.driver_code
LEFT JOIN dim_teams t ON f.team_id = t.team_id
LEFT JOIN dim_compounds c ON f.compound_id = c.compound_id
WHERE f.is_valid_pace_lap = TRUE
GROUP BY r.season, r.grand_prix_name, d.driver_code, t.team_name, c.compound_name;
