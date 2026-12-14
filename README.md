# F1 Telemetry & Race Strategy Warehouse

[![CI](https://github.com/wiecuuu77/f1-telemetry-warehouse/actions/workflows/ci.yml/badge.svg)](https://github.com/wiecuuu77/f1-telemetry-warehouse/actions/workflows/ci.yml)

Projekt hurtowni danych oraz modułowego potoku ETL opartego na danych okrążeń Formuły 1 (`Fast-F1`), zaprojektowanego w modelu gwiazdy (Star Schema) w bazie MySQL uruchamianej w kontenerze Docker.

> README robocze: notatki o tym, co jest zrobione i co dalej. Wersja „portfolio” na końcu prac.

---

## Uruchomienie

```bash
cp .env.example .env            # uzupełnij hasła (opcjonalnie F1_USERNAME / F1_PASSWORD)
docker compose up -d            # MySQL 8.0 na porcie 3307
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python main.py --year 2024 --round 1     # jedna runda
python main.py --year 2024 --round all   # wszystkie rozegrane rundy sezonu
```

`--round all` pomija wyścigi, które mają już udane ładowanie w `etl_runs`; `--force` przeładowuje wszystko. Błąd jednej rundy nie przerywa pozostałych.

Analizy (wynik jako tabela w terminalu):

```bash
python query.py sql/analysis/01_tyre_degradation_by_track.sql
python query.py sql/analysis/05_race_gap_to_leader.sql --race 202401
```

Testy i linter (bez sieci i bez bazy; to samo uruchamia CI na GitHubie):

```bash
pip install -r requirements-dev.txt
ruff check .
pytest
```

**Zmiana schematu:** `docker/init.sql` i `sql/views.sql` wykonują się tylko przy pierwszym starcie pustego wolumenu. Istniejącą bazę aktualizuje się bez kasowania danych migracjami z `docker/migrations/` (po kolei), a potem widokami i przeładowaniem:

```bash
python query.py --apply docker/migrations/001_lap_position_and_pits.sql
python query.py --apply sql/views.sql
python main.py --year 2024 --round all --force
```

---

## Status prac (Zrealizowano)

### 1. Infrastruktura i hurtownia danych (Docker + MySQL)
- `docker-compose.yml` z MySQL 8.0, trwałym wolumenem `mysql_data`, healthcheckiem i automatycznym wykonaniem `docker/init.sql` oraz `sql/views.sql`.
- Model gwiazdy (Star Schema):
  - wymiary: `dim_races`, `dim_drivers`, `dim_teams`, `dim_compounds`,
  - fakty: `fact_laps` (zespół jako `team_id` per okrążenie, bo kierowcy zmieniają zespoły między sezonami; pozycja i czas sesji na końcu okrążenia; flagi zjazdu/wyjazdu z boksu; `UNIQUE KEY (race_id, driver_code, lap_number)` pod idempotentny zapis),
  - audyt: `etl_runs`,
  - widoki analityczne w `sql/views.sql` (opis niżej).
- Migracje istniejącej bazy w `docker/migrations/`.
- Konfiguracja: publiczny szablon `.env.example`, lokalny `.env` poza Gitem. Port bazy na hoście: `3307` (→ `3306` w kontenerze).

### 2. Modułowy silnik ETL (`src/` + `main.py`)
- `src/extract.py` — pobieranie sesji wyścigu z `Fast-F1` z lokalnym cache w `cache/`, razem z komunikatami Race Control. Opcjonalne konto F1 (`F1_USERNAME` / `F1_PASSWORD` w `.env`) — bez niego komunikaty się nie pobiorą.
- `src/transform.py` — czyszczenie danych, `Timedelta` → milisekundy (`int`), braki → `None`, flagi `is_deleted` (track limits) i `is_valid_pace_lap` (bez 1. okrążenia, pit stopów, SC/VSC/żółtych flag, okrążeń bez czasu i skasowanych).
- `src/load.py` — idempotentne ładowanie wymiarów i faktów (`INSERT ... ON DUPLICATE KEY UPDATE`), sterownik `use_pure=True`, log każdego uruchomienia w `etl_runs` (RUNNING / SUCCESS / FAILED).
- `main.py` — CLI (`--year`, `--round N | all`, `--force`), `race_id = rok * 100 + runda` (np. `202401`).
- Załadowany cały **sezon 2024** (z kontem F1, więc z oznaczeniem track limits): 24 rundy, 26 604 okrążenia, 22 739 czystych okrążeń tempa, 328 skasowanych; 24 kierowców, 10 zespołów (Bearman: Ferrari w rundzie 2, Haas w rundach 17 i 21).

### 3. Testy (`tests/` + `pytest`)
- 33 testy na sztucznych danych, bez sieci i bez bazy:
  - `test_transform.py` — konwersja czasów, reguły flagi tempa (1. okrążenie, pit stop, SC/VSC/żółta flaga, brak czasu, track limits), wymiary, wartości `None` dla MySQL, wyrównanie indeksu,
  - `test_load.py` — atrapa połączenia MySQL: liczba parametrów INSERT, mapowanie `team_id` / `compound_id`, statusy SUCCESS / FAILED w `etl_runs`, rollback przy błędzie,
  - `test_main.py` — CLI (`--round N | all`), pomijanie załadowanych rund, `--force`, kontynuacja po błędzie jednej rundy,
  - `test_query.py` — dzielenie skryptów SQL na instrukcje (średniki w komentarzach).
- CI (`.github/workflows/ci.yml`): `ruff check` + `pytest` na Pythonie 3.12 przy każdym pushu do `main` i każdym PR. Reguły lintera w `ruff.toml`.

### 4. Warstwa analityczna (`sql/` + `query.py`)
- Widoki (`sql/views.sql`):
  - `v_driver_race_pace` — średnie tempo kierowcy na mieszance,
  - `v_stint_degradation` — degradacja opon na stincie: nachylenie regresji czasu okrążenia względem wieku opony (ms/okrążenie, min. 8 czystych okrążeń, bez okrążeń wolniejszych o > 5% od najszybszego w stincie; bez korekty na spalanie paliwa),
  - `v_gap_to_leader` — strata do lidera na końcu każdego okrążenia,
  - `v_pit_stops` — pit stopy z pozycją i czasem przed zjazdem oraz zmianą mieszanki,
  - `v_undercuts` — pojedynki o pozycję (obrońca ≤ 5 s przed atakującym, zjazd obrońcy 1–5 okrążeń później): strata przed i po, zysk czasu, czy undercut się udał.
- Zapytania (`sql/analysis/`), uruchamiane przez `query.py`:
  1. degradacja opon według toru i mieszanki,
  2. zarządzanie oponami według zespołu (degradacja względem stawki w tym samym wyścigu i na tej samej mieszance),
  3. najskuteczniejsze undercuty sezonu,
  4. skuteczność undercutu według zespołu,
  5. przebieg wyścigu: strata do lidera co 10 okrążeń (`--race`),
  6. zwycięzcy, przewaga nad P2 i okrążenia na prowadzeniu.
- Wnioski z sezonu 2024:
  - najszybsza degradacja mieszanki pośredniej: Las Vegas (113 ms/okrążenie) i Chiny (96); na kilku torach (Katar, Baku, Monako) spalanie paliwa przeważało nad zużyciem opon (wartości ujemne), a Kanada jest zaburzona przesychającym torem,
  - najdelikatniej z oponami: Ferrari (−11,7 ms/okrążenie względem stawki), najmniej: Alpine (+8,0); różnice są małe,
  - undercut przy zielonej fladze udał się w 43% ze 115 pojedynków, średnio dając 2,6 s,
  - wyniki zgadzają się z rzeczywistymi (np. VER w Bahrajnie +22,457 s, VER na Imoli +0,725 s). Wyjątek: Belgia — dane pokazują kolejność na mecie (RUS), a nie po dyskwalifikacji.

### 5. Notebook z wykresami (`notebooks/season_2024_analysis.ipynb`)
- Sześć wykresów na widokach i zapytaniach z `sql/`: strata do zwycięzcy okrążenie po okrążeniu (Imola), sposób liczenia degradacji na jednym stincie, degradacja według toru, zarządzanie oponami według zespołu, skuteczność undercutu, przewagi zwycięzców.
- Zapisany razem z wynikami, więc GitHub pokazuje wykresy bez uruchamiania. Ponowne uruchomienie: `jupyter notebook notebooks/season_2024_analysis.ipynb` (wymaga bazy z sezonem 2024 i `pip install -r requirements-dev.txt`).

---

## Do zrobienia (Następne kroki)

1. **Kolejne sezony** — załadować 2025 (`--round all`) i sprawdzić zmianę zespołu (np. HAM → Ferrari).
2. **Jakość danych** — korekta degradacji o spalanie paliwa, dane pogodowe (oznaczenie mokrych wyścigów), rozważyć `IsAccurate` z FastF1, oficjalne wyniki po karach (np. Belgia 2024).
3. **Porządki** — `fastf1.Cache.enable_cache` jest przestarzałe (ostrzeżenie FastF1 3.10), `print` → `logging`, osobny plik z bezpośrednimi zależnościami zamiast pełnego `pip freeze`.
4. **Dokumentacja portfolio** — diagram architektury, przykładowe wyniki zapytań.
