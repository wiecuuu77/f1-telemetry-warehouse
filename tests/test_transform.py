import pandas as pd
import pytest

from src.transform import (
    compute_valid_pace_flag,
    timedelta_to_ms,
    transform_results,
    transform_session_data,
    transform_weather,
)
from tests.factories import make_laps, make_results, make_weather, td

# --- timedelta_to_ms -------------------------------------------------------


def test_timedelta_to_ms_rounds_to_int_milliseconds():
    result = timedelta_to_ms(pd.Series([td(95.1234), td(60.0006)]))
    assert result.tolist() == [95123, 60001]
    assert all(type(v) is int for v in result)


def test_timedelta_to_ms_maps_missing_to_none():
    result = timedelta_to_ms(pd.Series([td(90), pd.NaT]))
    assert result.tolist() == [90000, None]


# --- compute_valid_pace_flag ----------------------------------------------


def test_clean_lap_is_valid(clean_lap):
    assert compute_valid_pace_flag(clean_lap).tolist() == [True]


@pytest.mark.parametrize(
    "override, reason",
    [
        ({"LapNumber": 1}, "pierwsze okrążenie"),
        ({"PitInTime": td(3000)}, "zjazd do boksu"),
        ({"PitOutTime": td(3000)}, "wyjazd z boksu"),
        ({"TrackStatus": "4"}, "Safety Car"),
        ({"TrackStatus": "6"}, "VSC"),
        ({"TrackStatus": "12"}, "żółta flaga w trakcie okrążenia"),
        ({"LapTime": pd.NaT}, "brak czasu okrążenia"),
        ({"Deleted": True}, "skasowane za track limits"),
    ],
)
def test_lap_is_excluded_from_pace(override, reason):
    laps = make_laps([override])
    assert compute_valid_pace_flag(laps).tolist() == [False], reason


def test_missing_deleted_info_does_not_exclude_lap():
    """Bez konta F1 kolumna Deleted bywa pusta — okrążenie ma wtedy zostać."""
    laps = make_laps([{"Deleted": None}])
    assert compute_valid_pace_flag(laps).tolist() == [True]


def test_missing_deleted_column_does_not_exclude_lap(clean_lap):
    laps = clean_lap.drop(columns=["Deleted"])
    assert compute_valid_pace_flag(laps).tolist() == [True]


# --- transform_session_data -----------------------------------------------


def test_race_dimension(fake_session):
    race = transform_session_data(fake_session, race_id=202402)["race"]
    assert race == {
        "race_id": 202402,
        "season": 2024,
        "round_number": 2,
        "grand_prix_name": "Saudi Arabian Grand Prix",
        "circuit_name": "Jeddah",
        "race_date": "2024-03-09",
    }


def test_drivers_dimension_has_full_names_and_no_team(fake_session):
    drivers = transform_session_data(fake_session, race_id=202402)["drivers"]
    # NOR jest tylko w wynikach (bez okrążeń), a i tak musi trafić do wymiaru
    assert drivers.to_dict("records") == [
        {"driver_code": "VER", "full_name": "Max Verstappen"},
        {"driver_code": "BEA", "full_name": "Oliver Bearman"},
        {"driver_code": "NOR", "full_name": "Lando Norris"},
    ]


def test_teams_and_compounds_are_unique_and_skip_missing(fake_session):
    result = transform_session_data(fake_session, race_id=202402)
    assert result["teams"] == ["Red Bull Racing", "Ferrari", "McLaren"]
    assert result["compounds"] == ["SOFT", "HARD"]


def test_fact_laps_values(fake_session):
    laps = transform_session_data(fake_session, race_id=202402)["laps"]

    assert len(laps) == 5
    assert (laps["race_id"] == 202402).all()
    assert laps["team_name"].tolist() == [
        "Red Bull Racing",
        "Red Bull Racing",
        "Red Bull Racing",
        "Ferrari",
        "Ferrari",
    ]
    assert laps.loc[1, "lap_time_ms"] == 95123
    assert laps["is_valid_pace_lap"].tolist() == [False, True, False, False, False]
    assert laps["is_deleted"].tolist() == [False, False, False, True, False]


def test_fact_laps_missing_values_are_none_for_mysql(fake_session):
    last_lap = transform_session_data(fake_session, race_id=202402)["laps"].iloc[4]
    for column in ["compound_name", "stint_number", "tyre_life", "lap_time_ms", "speed_trap_kmh"]:
        assert last_lap[column] is None, column


def test_fact_laps_align_with_non_default_index(fake_session):
    """Indeks laps nie musi zaczynać się od 0 — kolumny nie mogą się przesunąć."""
    fake_session.laps.index = [10, 11, 12, 13, 14]
    laps = transform_session_data(fake_session, race_id=202402)["laps"]
    assert laps["driver_code"].tolist() == ["VER", "VER", "VER", "BEA", "BEA"]
    assert laps["lap_number"].tolist() == [1, 2, 3, 2, 3]
    assert laps["team_name"].notna().all()


def test_fact_laps_position_session_time_and_pit_flags(fake_session):
    laps = transform_session_data(fake_session, race_id=202402)["laps"]
    assert laps["lap_end_session_ms"].tolist() == [3600000] * 5
    assert laps["position"].tolist() == [1, 1, 1, 1, 1]
    assert laps["is_pit_in_lap"].tolist() == [False, False, True, False, False]
    assert laps["is_pit_out_lap"].tolist() == [False] * 5


# --- pogoda ----------------------------------------------------------------


def test_weather_columns_and_session_time(fake_session):
    weather = transform_session_data(fake_session, race_id=202402)["weather"]

    assert list(weather.columns) == [
        "race_id", "session_time_ms", "air_temp_c", "track_temp_c", "humidity_pct",
        "pressure_mbar", "wind_speed_ms", "wind_direction_deg", "is_raining",
    ]
    assert weather["session_time_ms"].tolist() == [14093, 74084, 134000]
    assert weather["is_raining"].tolist() == [False, True, False]
    assert (weather["race_id"] == 202402).all()


def test_weather_missing_values_are_none(fake_session):
    weather = transform_session_data(fake_session, race_id=202402)["weather"]
    assert weather.loc[2, "track_temp_c"] is None


def test_weather_drops_duplicate_timestamps_and_missing_times():
    weather = transform_weather(
        make_weather(
            [
                {"Time": td(60), "TrackTemp": 30.0},
                {"Time": td(60), "TrackTemp": 31.0},
                {"Time": td(None)},
            ]
        ),
        race_id=202401,
    )
    assert weather["session_time_ms"].tolist() == [60000]
    assert weather.loc[0, "track_temp_c"] == 31.0


@pytest.mark.parametrize("weather", [None, pd.DataFrame()])
def test_no_weather_gives_empty_table(weather):
    assert transform_weather(weather, race_id=202401).empty


def test_session_without_weather_attribute(fake_session):
    del fake_session.weather_data
    assert transform_session_data(fake_session, race_id=202402)["weather"].empty


# --- oficjalne wyniki ------------------------------------------------------


def test_results_columns_and_values(fake_session):
    results = transform_session_data(fake_session, race_id=202402)["results"]

    assert results["driver_code"].tolist() == ["VER", "BEA", "NOR"]
    assert results["finish_position"].tolist() == [1, 2, 3]
    assert results["points"].tolist() == [25.0, 18.0, 0.0]
    assert results["grid_position"].tolist() == [1, 0, 3]  # 0 = start z alei serwisowej


def test_results_gap_is_zero_for_winner_and_ms_for_others(fake_session):
    results = transform_session_data(fake_session, race_id=202402)["results"]
    # zwycięzca ma w FastF1 czas całego wyścigu, zapisujemy 0
    assert results["gap_to_winner_ms"].tolist() == [0, 7500, None]


def test_disqualified_driver_is_not_classified(fake_session):
    results = transform_session_data(fake_session, race_id=202402)["results"]
    nor = results.set_index("driver_code").loc["NOR"]
    assert nor["classified_position"] == "D"
    assert not nor["is_classified"]
    assert nor["status"] == "Disqualified"


@pytest.mark.parametrize("results", [None, pd.DataFrame()])
def test_no_results_gives_empty_table(results):
    assert transform_results(results, race_id=202401).empty


def test_points_are_estimated_when_source_has_none():
    results = transform_results(
        make_results(
            [
                {"Points": 0.0},
                {"Abbreviation": "NOR", "Position": 2.0, "ClassifiedPosition": "2", "Points": None},
                {"Abbreviation": "PIA", "Position": 3.0, "ClassifiedPosition": "D", "Points": 0.0},
            ]
        ),
        race_id=202511,
    )
    assert results["points"].tolist() == [25.0, 18.0, 0.0]  # dyskwalifikacja = 0
    assert results["points_estimated"].all()


def test_points_from_source_are_kept(fake_session):
    results = transform_session_data(fake_session, race_id=202402)["results"]
    assert results["points"].tolist() == [25.0, 18.0, 0.0]
    assert not results["points_estimated"].any()


def test_results_without_official_classification_use_lap_data():
    """Jak Austria 2025: źródło ma tylko kolejność, bez statusu, punktów i okrążeń."""
    empty = {"ClassifiedPosition": "", "GridPosition": None, "Status": None,
             "Points": None, "Laps": None, "Time": td(None)}
    results = make_results(
        [
            {**empty, "Abbreviation": "NOR", "Position": 1.0},
            {**empty, "Abbreviation": "PIA", "Position": 2.0},
            {**empty, "Abbreviation": "VER", "Position": 3.0},
        ]
    )
    laps = make_laps(
        [{"Driver": "NOR", "LapNumber": 70}, {"Driver": "PIA", "LapNumber": 70},
         {"Driver": "VER", "LapNumber": 1}]
    )
    df = transform_results(results, race_id=202511, laps=laps).set_index("driver_code")

    assert df["laps_completed"].tolist() == [70, 70, 1]
    assert df["is_classified"].tolist() == [True, True, False]  # VER odpadł na 1. okrążeniu
    assert df["points"].tolist() == [25.0, 18.0, 0.0]
    assert df["points_estimated"].all()
    assert df["classified_position"].isna().all()
