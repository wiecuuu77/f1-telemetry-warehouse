import pandas as pd
import fastf1


def timedelta_to_ms(series: pd.Series) -> pd.Series:
    """Zamienia kolumnę Timedelta na milisekundy (int), a braki (NaT) na None."""
    ms = (series.dt.total_seconds() * 1000).round()
    return ms.astype(object).apply(lambda x: int(x) if pd.notna(x) else None)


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

    # 2. Wymiar kierowców (dim_drivers)
    drivers_df = (
        laps[["Driver", "Team"]]
        .drop_duplicates(subset=["Driver"])
        .rename(columns={"Driver": "driver_code", "Team": "team_name"})
    )
    # Pobieramy pełne imię i nazwisko z wyników sesji
    results_map = session.results.set_index("Abbreviation")["FullName"].to_dict()
    drivers_df["full_name"] = (
        drivers_df["driver_code"].map(results_map).fillna(drivers_df["driver_code"])
    )

    # 3. Wymiar mieszanek opon (dim_compounds)
    compounds = [
        str(c) for c in laps["Compound"].dropna().unique() if str(c).strip() != ""
    ]

    # 4. Tabela faktów (fact_laps)
    fact_df = pd.DataFrame()
    fact_df["race_id"] = [race_id] * len(laps)
    fact_df["driver_code"] = laps["Driver"].astype(str)
    fact_df["compound_name"] = laps["Compound"].where(laps["Compound"].notna(), None)
    fact_df["lap_number"] = laps["LapNumber"].astype(int)
    fact_df["stint_number"] = laps["Stint"].where(laps["Stint"].notna(), None)
    fact_df["tyre_life"] = laps["TyreLife"].where(laps["TyreLife"].notna(), None)

    fact_df["lap_time_ms"] = timedelta_to_ms(laps["LapTime"])
    fact_df["sector1_ms"] = timedelta_to_ms(laps["Sector1Time"])
    fact_df["sector2_ms"] = timedelta_to_ms(laps["Sector2Time"])
    fact_df["sector3_ms"] = timedelta_to_ms(laps["Sector3Time"])

    fact_df["speed_trap_kmh"] = laps["SpeedST"].where(laps["SpeedST"].notna(), None)
    fact_df["track_status"] = laps["TrackStatus"].astype(str)

    # Flaga czystego tempa wyścigowego (bez 1. okrążenia, pit stopów i Safety Cara)
    fact_df["is_valid_pace_lap"] = (
        (laps["LapNumber"] > 1)
        & (laps["PitInTime"].isna())
        & (laps["PitOutTime"].isna())
        & (laps["TrackStatus"].astype(str) == "1")
        & (laps["LapTime"].notna())
    )

    # Zamiana wszystkich pozostałych NaN z pandas na czyste None dla MySQL
    fact_df = fact_df.where(pd.notna(fact_df), None)

    return {
        "race": race_info,
        "drivers": drivers_df,
        "compounds": compounds,
        "laps": fact_df,
    }


if __name__ == "__main__":
    from extract import fetch_race_session

    session = fetch_race_session(2024, 1)
    transformed = transform_session_data(session, race_id=202401)

    print("Wyścig:", transformed["race"])
    print("Mieszanki:", transformed["compounds"])
    print("\nPrzykładowe oczyszczone okrążenia:")
    print(
        transformed["laps"][
            [
                "driver_code",
                "lap_number",
                "lap_time_ms",
                "compound_name",
                "tyre_life",
                "is_valid_pace_lap",
            ]
        ].head(10)
    )
