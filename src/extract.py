import os
import fastf1
import pandas as pd

CACHE_DIR = "cache"


def fetch_race_session(year: int, round_number: int) -> fastf1.core.Session:
    os.makedirs(CACHE_DIR, exist_ok=True)
    fastf1.Cache.enable_cache(CACHE_DIR)

    print(f"[EXTRACT] Pobieranie danych: Sezon {year}, Runda {round_number}... ")
    session = fastf1.get_session(year, round_number, "R")
    session.load(telemetry=False, weather=False, messages=False)
    print(
        f"[EXTRACT] Pobrano sesje: {session.event['EventName']} ({len(session.laps)} okrazen)"
    )
    return session


if __name__ == "__main__":
    test_session = fetch_race_session(2024, 1)
    print(
        test_session.laps[
            ["Driver", "LapNumber", "LapTime", "Compound", "TyreLife", "TrackStatus"]
        ].head(10)
    )
