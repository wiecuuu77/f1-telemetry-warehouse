import fastf1
import pandas as pd


def timedelta_to_ms(series: pd.Series) -> pd.Series:
    """Zamienia kolumnę Timedelta na milisekundy (int), a braki (NaT) na None."""
    if series.isna().all():  # kolumna z samymi NaT bywa typu datetime64, nie timedelta
        return pd.Series([None] * len(series), index=series.index, dtype=object)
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


# Punkty za miejsca 1-10 w niedzielnym wyścigu (od 2010; bez punktu za najszybsze okrążenie)
RACE_POINTS = {1: 25, 2: 18, 3: 15, 4: 12, 5: 10, 6: 8, 7: 6, 8: 4, 9: 2, 10: 1}


def transform_results(
    results: pd.DataFrame | None, race_id: int, laps: pd.DataFrame | None = None
) -> pd.DataFrame:
    """Oficjalne wyniki wyścigu pod fact_results (po karach i dyskwalifikacjach).

    FastF1 `Time` to czas wyścigu zwycięzcy i strata do zwycięzcy u pozostałych;
    zapisujemy stratę (0 dla zwycięzcy, None dla zdublowanych i nieukończonych).
    GridPosition 0 oznacza start z alei serwisowej.

    Dla części wyścigów (np. Austria 2025) źródło nie ma oficjalnej klasyfikacji:
    jest tylko kolejność z danych okrążeń, a status, punkty i okrążenia są puste.
    Wtedy okrążenia bierzemy z `laps`, sklasyfikowany = co najmniej 90% dystansu
    zwycięzcy (jak w regulaminie), a punkty liczymy z tabeli (points_estimated).
    """
    columns = [
        "race_id", "driver_code", "team_name", "grid_position", "finish_position",
        "classified_position", "is_classified", "status", "points", "points_estimated",
        "laps_completed", "gap_to_winner_ms",
    ]
    if results is None or results.empty:
        return pd.DataFrame(columns=columns)

    results = results[results["Abbreviation"].notna()]
    df = pd.DataFrame(index=results.index)
    df["race_id"] = race_id
    df["driver_code"] = results["Abbreviation"].astype(str)
    df["team_name"] = results["TeamName"]
    df["grid_position"] = results["GridPosition"]
    df["finish_position"] = results["Position"]
    df["laps_completed"] = results["Laps"]
    if laps is not None and df["laps_completed"].isna().all():
        laps_done = laps.groupby("Driver")["LapNumber"].max()
        df["laps_completed"] = df["driver_code"].map(laps_done).fillna(0)

    classified = results["ClassifiedPosition"].astype("string").fillna("")
    df["classified_position"] = classified.where(classified != "", None)
    if (classified != "").any():
        df["is_classified"] = classified.str.isdigit().astype(bool)
    else:
        winner_laps = df["laps_completed"].max()
        df["is_classified"] = df["laps_completed"].fillna(0) >= 0.9 * winner_laps
    df["status"] = results["Status"]
    df["points"] = results["Points"].fillna(0)
    # Brak punktów w źródle przy znanych miejscach: liczymy z tabeli, nieklasyfikowani 0
    estimated = df["points"].sum() == 0 and results["Position"].notna().any()
    if estimated:
        by_position = results["Position"].map(RACE_POINTS).fillna(0)
        df["points"] = by_position.where(df["is_classified"], 0).astype(float)
    df["points_estimated"] = estimated
    gap = timedelta_to_ms(results["Time"])
    df["gap_to_winner_ms"] = gap.where(results["Position"] != 1, 0)

    df = df[columns].astype(object).where(pd.notna(df[columns]), None)
    return df.reset_index(drop=True)


def _session_results(session) -> pd.DataFrame | None:
    """session.results albo None, jeśli FastF1 ich nie ma."""
    try:
        return session.results
    except Exception:  # FastF1 rzuca DataNotLoadedError, gdy wyniki nie zostały pobrane
        return None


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

    # 2. Wymiar kierowców (dim_drivers) - bez zespołu, bo ten zmienia się między sezonami.
    # Także kierowcy z wyników bez okrążeń (np. nie wystartował), żeby fact_results miał klucz.
    results = _session_results(session)
    result_codes = (
        results["Abbreviation"].dropna().astype(str).tolist() if results is not None else []
    )
    codes = list(dict.fromkeys([*laps["Driver"].astype(str), *result_codes]))
    drivers_df = pd.DataFrame({"driver_code": codes})
    results_map = session.results.set_index("Abbreviation")["FullName"].to_dict()
    drivers_df["full_name"] = (
        drivers_df["driver_code"].map(results_map).fillna(drivers_df["driver_code"])
    )

    # 3. Wymiary zespołów i mieszanek opon (dim_teams, dim_compounds)
    result_teams = results["TeamName"].dropna().tolist() if results is not None else []
    teams = [
        str(t)
        for t in dict.fromkeys([*laps["Team"].dropna(), *result_teams])
        if str(t).strip() != ""
    ]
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
        "results": transform_results(results, race_id, laps),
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
