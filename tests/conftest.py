"""Wspólne dane testowe: mała, sztuczna sesja wyścigu zamiast prawdziwego FastF1.

Testy nie korzystają z sieci ani z bazy danych.
"""

from types import SimpleNamespace

import pandas as pd
import pytest

from tests.factories import NaT, make_laps, make_weather, td


@pytest.fixture
def clean_lap():
    return make_laps([{}])


@pytest.fixture
def fake_session():
    """Sesja z dwoma kierowcami, w tym jednym okrążeniem pit stopu i jednym skasowanym."""
    laps = make_laps(
        [
            {"LapNumber": 1, "TyreLife": 1.0},
            {"LapNumber": 2},
            {"LapNumber": 3, "PitInTime": td(5000)},
            {
                "Driver": "BEA",
                "Team": "Ferrari",
                "LapNumber": 2,
                "Compound": "HARD",
                "Deleted": True,
            },
            {
                "Driver": "BEA",
                "Team": "Ferrari",
                "LapNumber": 3,
                "Compound": None,
                "Stint": None,
                "TyreLife": None,
                "LapTime": NaT,
                "SpeedST": None,
            },
        ]
    )
    event = pd.Series(
        {
            "year": 2024,
            "RoundNumber": 2,
            "EventName": "Saudi Arabian Grand Prix",
            "Location": "Jeddah",
            "EventDate": pd.Timestamp("2024-03-09"),
        }
    )
    results = pd.DataFrame(
        {"Abbreviation": ["VER", "BEA"], "FullName": ["Max Verstappen", "Oliver Bearman"]}
    )
    weather = make_weather(
        [
            {"Time": td(14.093)},
            {"Time": td(74.084), "Rainfall": True, "TrackTemp": 25.0},
            {"Time": td(134.0), "TrackTemp": None},
        ]
    )
    return SimpleNamespace(laps=laps, event=event, results=results, weather_data=weather)
