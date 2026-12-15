import fastf1
import pandas as pd


def timedelta_to_ms(series: pd.Series) -> pd.Series:
    """Zamienia kolumnę Timedelta na milisekundy (int), a braki (NaT) na None."""
    ms = (series.dt.total_seconds() * 1000).round()
    # dtype=object wprost: .apply() w pandas 3 zamieniał wynik z powrotem na float/NaN
    values = [int(x) if pd.notna(x) else None for x in ms]
    return pd.Series(values, index=series.index, dtype=object)


def _bool_column(laps: pd.DataFrame, column: str) -> pd.Series:
    """Zwraca kolumnę logiczną; brak kolumny lub brak wartości traktuje jako False."""
    if column not in laps.columns:
        return pd.Series(False, index=laps.index)
    return laps[column].astype("boolean").fillna(False).astype(bool)


def compute_valid_pace_flag(laps: pd.DataFrame) -> pd.Series:
    """Flaga czystego tempa wyścigowego.

    Wyklucza: 1. okrążenie, okrążenia wjazdowe/wyjazdowe z alei serwisowej,
    okrążenia pod SC/VSC/żółtą flagą (TrackStatus inny niż '1'),
    okrążenia bez czasu oraz okrążenia skasowane za track limits.
    """
    return (
        (laps["LapNumber"] > 1)
        & laps["PitInTime"].isna()
        & laps["PitOutTime"].isna()
        & (laps["TrackStatus"].astype(str) == "1")
        & laps["LapTime"].notna()
        & ~_bool_column(laps, "Deleted")
    )


WEATHER_COLUMNS = {
    "AirTemp": "air_temp_c",
    "TrackTemp": "track_temp_c",
    "Humidity": "humidity_pct",
    "Pressure": "pressure_mbar",
    "WindSpeed": "wind_speed_ms",
    "WindDirection": "wind_direction_deg",
}


def transform_weather(weather: pd.DataFrame | None, race_id: int) -> pd.DataFrame:
    """Próbki pogody sesji pod fact_weather; brak danych daje pustą tabelę.

    Czas próbki to czas sesji w ms, ten sam zegar co lap_end_session_ms.
    """
    columns = ["race_id", "session_time_ms", *WEATHER_COLUMNS.values(), "is_raining"]
    if weather is None or weather.empty:
        return pd.DataFrame(columns=columns)

    weather = weather[weather["Time"].notna()]
    df = pd.DataFrame(index=weather.index)
    df["race_id"] = race_id
    df["session_time_ms"] = timedelta_to_ms(weather["Time"])
    for source, target in WEATHER_COLUMNS.items():
        df[target] = weather[source] if source in weather.columns else None
    df["is_raining"] = _bool_column(weather, "Rainfall")

    # Ta sama milisekunda dwa razy złamałaby klucz główny (race_id, session_time_ms)
    df = df.drop_duplicates(subset="session_time_ms", keep="last")
    df = df[columns].astype(object).where(pd.notna(df[columns]), None)
    return df.reset_index(drop=True)


def _session_weather(session) -> pd.DataFrame | None:
    """weather_data sesji albo None, jeśli FastF1 nie ma pogody dla tej sesji."""
    try:
        return session.weather_data
    except Exception:  # FastF1 rzuca DataNotLoadedError, gdy pogoda nie została pobrana
        return None


def transform_session_data(session: fastf1.core.Session, race_id: int) -> dict:
    """Czyści dane sesji i zwraca gotowe słowniki/DataFrame'y pod tabele wymiarów i faktów."""
    laps = session.laps.copy()

    # 1. Wymiar wyścigu (dim_races)
    race_info = {
        "race_id": race_id,
        "season": int(session.event.year),
        "round_number": int(session.event["RoundNumber"]),
        "grand_prix_name": str(session.event["EventName"]),
        "circuit_name": str(session.event["Location"]),
        "race_date": session.event["EventDate"].strftime("%Y-%m-%d"),
    }

    # 2. Wymiar kierowców (dim_drivers) - bez zespołu, bo ten zmienia się między sezonami
    drivers_df = (
        laps[["Driver"]]
        .drop_duplicates()
        .rename(columns={"Driver": "driver_code"})
        .reset_index(drop=True)
    )
    results_map = session.results.set_index("Abbreviation")["FullName"].to_dict()
    drivers_df["full_name"] = (
        drivers_df["driver_code"].map(results_map).fillna(drivers_df["driver_code"])
    )

    # 3. Wymiary zespołów i mieszanek opon (dim_teams, dim_compounds)
    teams = [str(t) for t in laps["Team"].dropna().unique() if str(t).strip() != ""]
    compounds = [
        str(c) for c in laps["Compound"].dropna().unique() if str(c).strip() != ""
    ]

    # 4. Tabela faktów (fact_laps) - indeks zgodny z `laps`, żeby kolumny się wyrównały
    fact_df = pd.DataFrame(index=laps.index)
    fact_df["race_id"] = race_id
    fact_df["driver_code"] = laps["Driver"].astype(str)
    fact_df["team_name"] = laps["Team"]
    fact_df["compound_name"] = laps["Compound"]
    fact_df["lap_number"] = laps["LapNumber"].astype(int)
    fact_df["stint_number"] = laps["Stint"]
    fact_df["tyre_life"] = laps["TyreLife"]

    fact_df["lap_time_ms"] = timedelta_to_ms(laps["LapTime"])
    fact_df["sector1_ms"] = timedelta_to_ms(laps["Sector1Time"])
    fact_df["sector2_ms"] = timedelta_to_ms(laps["Sector2Time"])
    fact_df["sector3_ms"] = timedelta_to_ms(laps["Sector3Time"])

    fact_df["speed_trap_kmh"] = laps["SpeedST"]
    fact_df["track_status"] = laps["TrackStatus"].astype(str)

    # Pozycja i czas sesji na końcu okrążenia - podstawa do strat czasowych między kierowcami
    fact_df["position"] = laps["Position"]
    fact_df["lap_end_session_ms"] = timedelta_to_ms(laps["Time"])
    fact_df["is_pit_in_lap"] = laps["PitInTime"].notna()
    fact_df["is_pit_out_lap"] = laps["PitOutTime"].notna()

    fact_df["is_deleted"] = _bool_column(laps, "Deleted")
    fact_df["is_valid_pace_lap"] = compute_valid_pace_flag(laps)

    # Zamiana wszystkich pozostałych NaN z pandas na czyste None dla MySQL
    fact_df = fact_df.astype(object).where(pd.notna(fact_df), None)
    fact_df = fact_df.reset_index(drop=True)

    return {
        "race": race_info,
        "drivers": drivers_df,
        "teams": teams,
        "compounds": compounds,
        "laps": fact_df,
        "weather": transform_weather(_session_weather(session), race_id),
    }


if __name__ == "__main__":
    from src.extract import fetch_race_session

    session = fetch_race_session(2024, 1)
    transformed = transform_session_data(session, race_id=202401)

    print("Wyścig:", transformed["race"])
    print("Zespoły:", transformed["teams"])
    print("Mieszanki:", transformed["compounds"])
    print("\nPrzykładowe oczyszczone okrążenia:")
    print(
        transformed["laps"][
            [
                "driver_code",
                "team_name",
                "lap_number",
                "lap_time_ms",
                "compound_name",
                "tyre_life",
                "is_deleted",
                "is_valid_pace_lap",
            ]
        ].head(10)
    )
