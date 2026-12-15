import os

import fastf1
from dotenv import load_dotenv

load_dotenv()  # F1_USERNAME / F1_PASSWORD dla FastF1 (opcjonalnie)

CACHE_DIR = "cache"


def fetch_race_session(year: int, round_number: int) -> fastf1.core.Session:
    os.makedirs(CACHE_DIR, exist_ok=True)
    fastf1.Cache.enable_cache(CACHE_DIR)

    print(f"[EXTRACT] Pobieranie danych: Sezon {year}, Runda {round_number}... ")
    session = fastf1.get_session(year, round_number, "R")
    # messages=True: komunikaty Race Control są potrzebne do kolumny `Deleted` (track limits)
    # weather=True: temperatura, opady i wiatr mniej więcej co minutę (fact_weather)
    session.load(telemetry=False, weather=True, messages=True)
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
