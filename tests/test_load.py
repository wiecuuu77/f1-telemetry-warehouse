"""Testy ładowania na atrapie połączenia MySQL (bez prawdziwej bazy)."""

import pytest

import src.load as load
from src.transform import transform_session_data


class FakeCursor:
    """Udaje kursor MySQL: zapamiętuje zapytania i nadaje id w tabelach słownikowych."""

    def __init__(self, fail_on=None):
        self.queries = []
        self.lap_records = self.weather_records = self.result_records = None
        self.teams, self.compounds = {}, {}
        self.lastrowid = 7
        self.fail_on = fail_on
        self._last_select = None

    def execute(self, sql, params=None):
        if self.fail_on and self.fail_on in sql:
            raise RuntimeError("symulowany błąd bazy")
        self.queries.append((sql, params))
        if "INTO dim_teams" in sql:
            self.teams.setdefault(params[0], len(self.teams) + 1)
        if "INTO dim_compounds" in sql:
            self.compounds.setdefault(params[0], len(self.compounds) + 1)
        if sql.startswith("SELECT"):
            self._last_select = sql

    def fetchall(self):
        source = self.teams if "dim_teams" in self._last_select else self.compounds
        return list(source.items())

    def executemany(self, sql, records):
        self.queries.append((sql, None))
        if "INTO fact_laps" in sql:
            self.lap_sql, self.lap_records = sql, records
        if "INTO fact_weather" in sql:
            self.weather_sql, self.weather_records = sql, records
        if "INTO fact_results" in sql:
            self.result_sql, self.result_records = sql, records

    def close(self):
        pass

    def etl_status_updates(self):
        return [sql for sql, _ in self.queries if sql.strip().startswith("UPDATE etl_runs")]


class FakeConnection:
    def __init__(self, cursor):
        self._cursor = cursor
        self.commits = self.rollbacks = 0

    def cursor(self):
        return self._cursor

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        pass


@pytest.fixture
def fake_db(monkeypatch):
    def connect(cursor=None):
        conn = FakeConnection(cursor or FakeCursor())
        monkeypatch.setattr(load, "get_db_connection", lambda: conn)
        return conn

    return connect


def test_lap_records_match_insert_placeholders(fake_session, fake_db):
    conn = fake_db()
    load.load_warehouse_data(transform_session_data(fake_session, race_id=202402))

    cursor = conn.cursor()
    placeholders = cursor.lap_sql.count("%s")
    assert len(cursor.lap_records) == 5
    assert all(len(record) == placeholders for record in cursor.lap_records)


def test_laps_get_team_and_compound_ids(fake_session, fake_db):
    conn = fake_db()
    load.load_warehouse_data(transform_session_data(fake_session, race_id=202402))

    cursor = conn.cursor()
    team_ids = [record[2] for record in cursor.lap_records]
    compound_ids = [record[3] for record in cursor.lap_records]
    red_bull, ferrari = cursor.teams["Red Bull Racing"], cursor.teams["Ferrari"]
    assert team_ids == [red_bull, red_bull, red_bull, ferrari, ferrari]
    assert compound_ids[-1] is None  # okrążenie bez mieszanki


def test_successful_load_marks_run_as_success(fake_session, fake_db):
    conn = fake_db()
    load.load_warehouse_data(transform_session_data(fake_session, race_id=202402))

    updates = conn.cursor().etl_status_updates()
    assert len(updates) == 1 and "SUCCESS" in updates[0]
    assert conn.rollbacks == 0


def test_failed_load_rolls_back_marks_failed_and_reraises(fake_session, fake_db):
    conn = fake_db(FakeCursor(fail_on="INTO dim_races"))

    with pytest.raises(RuntimeError, match="symulowany błąd bazy"):
        load.load_warehouse_data(transform_session_data(fake_session, race_id=202402))

    assert conn.rollbacks == 1
    updates = conn.cursor().etl_status_updates()
    assert len(updates) == 1 and "FAILED" in updates[0]


def test_weather_records_match_insert_placeholders(fake_session, fake_db):
    conn = fake_db()
    load.load_warehouse_data(transform_session_data(fake_session, race_id=202402))

    cursor = conn.cursor()
    assert len(cursor.weather_records) == 3
    assert all(len(r) == cursor.weather_sql.count("%s") for r in cursor.weather_records)
    first = cursor.weather_records[0]
    assert first[:2] == (202402, 14093)
    assert first[-1] is False
    assert cursor.weather_records[2][3] is None  # brak temperatury toru


def test_session_without_weather_loads_laps_only(fake_session, fake_db):
    del fake_session.weather_data
    conn = fake_db()
    load.load_warehouse_data(transform_session_data(fake_session, race_id=202402))

    cursor = conn.cursor()
    assert cursor.weather_records is None
    assert len(cursor.lap_records) == 5


def test_result_records_match_placeholders_and_map_teams(fake_session, fake_db):
    conn = fake_db()
    load.load_warehouse_data(transform_session_data(fake_session, race_id=202402))

    cursor = conn.cursor()
    assert len(cursor.result_records) == 3
    assert all(len(r) == cursor.result_sql.count("%s") for r in cursor.result_records)
    ver, bea, nor = cursor.result_records
    assert ver[:3] == (202402, "VER", cursor.teams["Red Bull Racing"])
    assert nor[2] == cursor.teams["McLaren"]  # zespół tylko z wyników też ma id
    assert nor[5:8] == ("D", False, "Disqualified")
    assert ver[9] is False  # punkty ze źródła, nie wyliczone
    assert bea[-1] == 7500
