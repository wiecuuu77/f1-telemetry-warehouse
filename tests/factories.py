"""Fabryki sztucznych danych w formacie FastF1."""

import pandas as pd

NaT = pd.NaT


def td(seconds):
    return pd.Timedelta(seconds=seconds) if seconds is not None else NaT


def make_results(rows):
    """Oficjalne wyniki w formacie FastF1 (session.results)."""
    base = {
        "Abbreviation": "VER",
        "FullName": "Max Verstappen",
        "TeamName": "Red Bull Racing",
        "Position": 1.0,
        "ClassifiedPosition": "1",
        "GridPosition": 1.0,
        "Status": "Finished",
        "Points": 25.0,
        "Laps": 50.0,
        "Time": td(5000),
    }
    return pd.DataFrame([{**base, **row} for row in rows])


def make_weather(rows):
    """Próbki pogody w formacie FastF1 (session.weather_data)."""
    base = {
        "Time": td(60),
        "AirTemp": 18.9,
        "Humidity": 46.0,
        "Pressure": 1017.1,
        "Rainfall": False,
        "TrackTemp": 26.5,
        "WindDirection": 162,
        "WindSpeed": 0.9,
    }
    return pd.DataFrame([{**base, **row} for row in rows])


def make_laps(rows):
    """Buduje DataFrame okrążeń w formacie FastF1 z listy słowników.

    Każdy wiersz zaczyna od wartości „czystego” okrążenia, a test nadpisuje tylko
    to, co go interesuje.
    """
    base = {
        "Driver": "VER",
        "Team": "Red Bull Racing",
        "LapNumber": 2,
        "Stint": 1.0,
        "TyreLife": 2.0,
        "Compound": "SOFT",
        "LapTime": td(95.123),
        "Sector1Time": td(30.0),
        "Sector2Time": td(40.0),
        "Sector3Time": td(25.123),
        "SpeedST": 300.5,
        "TrackStatus": "1",
        "Position": 1.0,
        "Time": td(3600),
        "PitInTime": NaT,
        "PitOutTime": NaT,
        "Deleted": False,
    }
    return pd.DataFrame([{**base, **row} for row in rows])
