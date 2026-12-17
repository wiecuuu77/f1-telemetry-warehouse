import os
from datetime import datetime

import mysql.connector
import pandas as pd
from dotenv import load_dotenv

load_dotenv()


def get_db_connection():
    """Tworzy połączenie z bazą danych MySQL na podstawie pliku .env."""
    return mysql.connector.connect(
        host=os.getenv("MYSQL_HOST", "127.0.0.1"),
        port=int(os.getenv("MYSQL_PORT", "3307")),
        user=os.getenv("MYSQL_USER", "f1_user"),
        password=os.getenv("MYSQL_PASSWORD", "f1_password_here"),
        database=os.getenv("MYSQL_DATABASE", "f1_warehouse"),
        use_pure=True,
    )


def get_loaded_race_ids() -> set[int]:
    """race_id wyścigów, które mają w etl_runs co najmniej jedno udane ładowanie."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT DISTINCT race_id FROM etl_runs WHERE status = 'SUCCESS'")
        return {int(row[0]) for row in cursor.fetchall()}
    finally:
        conn.close()


def clean_val(val):
    """Zamienia wartości NaN/NaT z pandas na czysty Pythonowy None dla MySQL."""
    return None if pd.isna(val) else val


def _opt(val, cast):
    """Rzutuje wartość albo zwraca None dla braków."""
    return None if pd.isna(val) else cast(val)


def weather_rows(weather: pd.DataFrame | None) -> list[tuple]:
    """Krotki pod INSERT do fact_weather, w kolejności kolumn zapytania."""
    if weather is None or weather.empty:
        return []
    return [
        (
            int(row["race_id"]),
            int(row["session_time_ms"]),
            _opt(row["air_temp_c"], float),
            _opt(row["track_temp_c"], float),
            _opt(row["humidity_pct"], float),
            _opt(row["pressure_mbar"], float),
            _opt(row["wind_speed_ms"], float),
            _opt(row["wind_direction_deg"], int),
            bool(row["is_raining"]),
        )
        for _, row in weather.iterrows()
    ]


def result_rows(results: pd.DataFrame | None, team_map: dict) -> list[tuple]:
    """Krotki pod INSERT do fact_results, w kolejności kolumn zapytania."""
    if results is None or results.empty:
        return []
    return [
        (
            int(row["race_id"]),
            str(row["driver_code"]),
            team_map.get(row["team_name"]) if row["team_name"] is not None else None,
            _opt(row["grid_position"], int),
            _opt(row["finish_position"], int),
            row["classified_position"],
            bool(row["is_classified"]),
            row["status"],
            float(row["points"]),
            bool(row["points_estimated"]),
            _opt(row["laps_completed"], int),
            _opt(row["gap_to_winner_ms"], int),
        )
        for _, row in results.iterrows()
    ]


def load_warehouse_data(transformed_data: dict):
    """Ładuje wymiary oraz tabelę faktów do MySQL z użyciem idempotentnego UPSERT."""
    conn = get_db_connection()
    cursor = conn.cursor()
    race = transformed_data["race"]
    race_id = race["race_id"]

    # 1. Start logu w etl_runs
    cursor.execute(
        "INSERT INTO etl_runs (race_id, started_at, status) VALUES (%s, %s, 'RUNNING')",
        (race_id, datetime.now()),
    )
    run_id = cursor.lastrowid
    conn.commit()

    try:
        # 2. Ładowanie dim_races
        cursor.execute(
            """
            INSERT INTO dim_races (race_id, season, round_number, grand_prix_name, circuit_name, race_date)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                grand_prix_name = VALUES(grand_prix_name),
                circuit_name = VALUES(circuit_name),
                race_date = VALUES(race_date)
            """,
            (
                race["race_id"],
                race["season"],
                race["round_number"],
                race["grand_prix_name"],
                race["circuit_name"],
                race["race_date"],
            ),
        )

        # 3. Ładowanie dim_drivers
        for _, row in transformed_data["drivers"].iterrows():
            cursor.execute(
                """
                INSERT INTO dim_drivers (driver_code, full_name)
                VALUES (%s, %s)
                ON DUPLICATE KEY UPDATE
                    full_name = VALUES(full_name)
                """,
                (row["driver_code"], row["full_name"]),
            )

        # 4. Ładowanie dim_teams i pobranie mapy nazwa -> team_id
        for team in transformed_data["teams"]:
            cursor.execute(
                "INSERT IGNORE INTO dim_teams (team_name) VALUES (%s)", (team,)
            )

        cursor.execute("SELECT team_name, team_id FROM dim_teams")
        team_map = dict(cursor.fetchall())

        # 5. Ładowanie dim_compounds i pobranie mapy nazwa -> compound_id
        for compound in transformed_data["compounds"]:
            cursor.execute(
                "INSERT IGNORE INTO dim_compounds (compound_name) VALUES (%s)",
                (compound,),
            )

        cursor.execute("SELECT compound_name, compound_id FROM dim_compounds")
        compound_map = dict(cursor.fetchall())

        # 6. Ładowanie fact_laps (UPSERT)
        laps_df = transformed_data["laps"]
        insert_lap_sql = """
            INSERT INTO fact_laps (
                race_id, driver_code, team_id, compound_id, lap_number, stint_number,
                tyre_life, lap_time_ms, sector1_ms, sector2_ms, sector3_ms,
                speed_trap_kmh, track_status, position, lap_end_session_ms,
                is_pit_in_lap, is_pit_out_lap, is_deleted, is_valid_pace_lap
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                team_id = VALUES(team_id),
                compound_id = VALUES(compound_id),
                stint_number = VALUES(stint_number),
                tyre_life = VALUES(tyre_life),
                lap_time_ms = VALUES(lap_time_ms),
                sector1_ms = VALUES(sector1_ms),
                sector2_ms = VALUES(sector2_ms),
                sector3_ms = VALUES(sector3_ms),
                speed_trap_kmh = VALUES(speed_trap_kmh),
                track_status = VALUES(track_status),
                position = VALUES(position),
                lap_end_session_ms = VALUES(lap_end_session_ms),
                is_pit_in_lap = VALUES(is_pit_in_lap),
                is_pit_out_lap = VALUES(is_pit_out_lap),
                is_deleted = VALUES(is_deleted),
                is_valid_pace_lap = VALUES(is_valid_pace_lap)
        """

        records = []
        for _, row in laps_df.iterrows():
            c_name = clean_val(row["compound_name"])
            compound_id = compound_map.get(c_name) if c_name else None
            t_name = clean_val(row["team_name"])
            team_id = team_map.get(t_name) if t_name else None

            records.append(
                (
                    int(row["race_id"]),
                    str(row["driver_code"]),
                    team_id,
                    compound_id,
                    int(row["lap_number"]),
                    int(row["stint_number"]) if pd.notna(row["stint_number"]) else None,
                    int(row["tyre_life"]) if pd.notna(row["tyre_life"]) else None,
                    int(row["lap_time_ms"]) if pd.notna(row["lap_time_ms"]) else None,
                    int(row["sector1_ms"]) if pd.notna(row["sector1_ms"]) else None,
                    int(row["sector2_ms"]) if pd.notna(row["sector2_ms"]) else None,
                    int(row["sector3_ms"]) if pd.notna(row["sector3_ms"]) else None,
                    float(row["speed_trap_kmh"])
                    if pd.notna(row["speed_trap_kmh"])
                    else None,
                    clean_val(row["track_status"]),
                    int(row["position"]) if pd.notna(row["position"]) else None,
                    int(row["lap_end_session_ms"])
                    if pd.notna(row["lap_end_session_ms"])
                    else None,
                    bool(row["is_pit_in_lap"]),
                    bool(row["is_pit_out_lap"]),
                    bool(row["is_deleted"]),
                    bool(row["is_valid_pace_lap"]),
                )
            )

        cursor.executemany(insert_lap_sql, records)

        # 7. Ładowanie fact_weather (UPSERT po race_id + czasie sesji)
        weather_records = weather_rows(transformed_data.get("weather"))
        if weather_records:
            cursor.executemany(
                """
                INSERT INTO fact_weather (
                    race_id, session_time_ms, air_temp_c, track_temp_c, humidity_pct,
                    pressure_mbar, wind_speed_ms, wind_direction_deg, is_raining
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    air_temp_c = VALUES(air_temp_c),
                    track_temp_c = VALUES(track_temp_c),
                    humidity_pct = VALUES(humidity_pct),
                    pressure_mbar = VALUES(pressure_mbar),
                    wind_speed_ms = VALUES(wind_speed_ms),
                    wind_direction_deg = VALUES(wind_direction_deg),
                    is_raining = VALUES(is_raining)
                """,
                weather_records,
            )

        # 8. Ładowanie fact_results (UPSERT po race_id + kierowcy)
        result_records = result_rows(transformed_data.get("results"), team_map)
        if result_records:
            cursor.executemany(
                """
                INSERT INTO fact_results (
                    race_id, driver_code, team_id, grid_position, finish_position,
                    classified_position, is_classified, status, points, points_estimated,
                    laps_completed, gap_to_winner_ms
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    team_id = VALUES(team_id),
                    grid_position = VALUES(grid_position),
                    finish_position = VALUES(finish_position),
                    classified_position = VALUES(classified_position),
                    is_classified = VALUES(is_classified),
                    status = VALUES(status),
                    points = VALUES(points),
                    points_estimated = VALUES(points_estimated),
                    laps_completed = VALUES(laps_completed),
                    gap_to_winner_ms = VALUES(gap_to_winner_ms)
                """,
                result_records,
            )

        # 9. Aktualizacja logu na SUCCESS
        cursor.execute(
            """
            UPDATE etl_runs
            SET finished_at = %s, rows_loaded = %s, status = 'SUCCESS'
            WHERE run_id = %s
            """,
            (datetime.now(), len(records), run_id),
        )
        conn.commit()
        print(
            f"[LOAD] Pomyślnie załadowano {len(records)} okrążeń "
            f"i {len(weather_records)} próbek pogody do hurtowni MySQL!"
        )

    except Exception:
        conn.rollback()
        try:
            cursor.execute(
                "UPDATE etl_runs SET finished_at = %s, status = 'FAILED' WHERE run_id = %s",
                (datetime.now(), run_id),
            )
            conn.commit()
        except mysql.connector.Error as log_err:
            # Nie przykrywamy pierwotnego błędu, jeśli padło samo połączenie
            print(f"[LOAD] Nie udało się zapisać statusu FAILED w etl_runs: {log_err}")
        raise
    finally:
        cursor.close()
        conn.close()
