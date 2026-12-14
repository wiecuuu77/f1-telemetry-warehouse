import argparse

import pytest

import main


def test_make_race_id():
    assert main.make_race_id(2024, 1) == 202401
    assert main.make_race_id(2024, 24) == 202424


@pytest.mark.parametrize("value, expected", [("7", 7), ("all", "all")])
def test_parse_round_accepts_number_or_all(value, expected):
    assert main.parse_round(value) == expected


def test_parse_round_rejects_other_text():
    with pytest.raises(argparse.ArgumentTypeError):
        main.parse_round("abc")


@pytest.fixture
def season(monkeypatch):
    """run_season z podmienionym harmonogramem, bazą i pipeline'em."""
    calls = []

    def configure(rounds, loaded=(), failing=()):
        monkeypatch.setattr(main, "completed_rounds", lambda year: list(rounds))
        monkeypatch.setattr(main, "get_loaded_race_ids", lambda: set(loaded))

        def fake_pipeline(year, round_number):
            calls.append(round_number)
            if round_number in failing:
                raise RuntimeError("brak danych")

        monkeypatch.setattr(main, "run_pipeline", fake_pipeline)
        return calls

    return configure


def test_run_season_skips_already_loaded_rounds(season):
    calls = season(rounds=[1, 2, 3], loaded={202401, 202402})
    main.run_season(2024)
    assert calls == [3]


def test_run_season_force_reloads_everything(season):
    calls = season(rounds=[1, 2, 3], loaded={202401, 202402})
    main.run_season(2024, force=True)
    assert calls == [1, 2, 3]


def test_run_season_continues_after_failure_and_exits_with_error(season, capsys):
    calls = season(rounds=[1, 2, 3], failing={2})

    with pytest.raises(SystemExit) as exit_info:
        main.run_season(2024)

    assert exit_info.value.code == 1
    assert calls == [1, 2, 3]
    assert "Nieudane: [2]" in capsys.readouterr().out
