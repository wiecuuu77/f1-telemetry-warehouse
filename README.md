# F1 Telemetry & Race Strategy Warehouse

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

Testy (bez sieci i bez bazy):

```bash
pip install -r requirements-dev.txt
pytest
```

**Zmiana schematu:** `docker/init.sql` wykonuje się tylko przy pierwszym starcie pustego wolumenu. Po zmianach w schemacie: `docker compose down -v && docker compose up -d`, a potem ponowne załadowanie wyścigów.

---

## Status prac (Zrealizowano)

### 1. Infrastruktura i hurtownia danych (Docker + MySQL)
- `docker-compose.yml` z MySQL 8.0, trwałym wolumenem `mysql_data`, healthcheckiem i automatycznym wykonaniem `docker/init.sql`.
- Model gwiazdy (Star Schema):
  - wymiary: `dim_races`, `dim_drivers`, `dim_teams`, `dim_compounds`,
  - fakty: `fact_laps` (zespół jako `team_id` per okrążenie, bo kierowcy zmieniają zespoły między sezonami; `UNIQUE KEY (race_id, driver_code, lap_number)` pod idempotentny zapis),
  - audyt: `etl_runs`,
  - widok analityczny: `v_driver_race_pace`.
- Konfiguracja: publiczny szablon `.env.example`, lokalny `.env` poza Gitem. Port bazy na hoście: `3307` (→ `3306` w kontenerze).

### 2. Modułowy silnik ETL (`src/` + `main.py`)
- `src/extract.py` — pobieranie sesji wyścigu z `Fast-F1` z lokalnym cache w `cache/`, razem z komunikatami Race Control. Opcjonalne konto F1 (`F1_USERNAME` / `F1_PASSWORD` w `.env`) — bez niego komunikaty się nie pobiorą.
- `src/transform.py` — czyszczenie danych, `Timedelta` → milisekundy (`int`), braki → `None`, flagi `is_deleted` (track limits) i `is_valid_pace_lap` (bez 1. okrążenia, pit stopów, SC/VSC/żółtych flag, okrążeń bez czasu i skasowanych).
- `src/load.py` — idempotentne ładowanie wymiarów i faktów (`INSERT ... ON DUPLICATE KEY UPDATE`), sterownik `use_pure=True`, log każdego uruchomienia w `etl_runs` (RUNNING / SUCCESS / FAILED).
- `main.py` — CLI (`--year`, `--round N | all`, `--force`), `race_id = rok * 100 + runda` (np. `202401`).
- Załadowany cały **sezon 2024** (z kontem F1, więc z oznaczeniem track limits): 24 rundy, 26 604 okrążenia, 22 739 czystych okrążeń tempa, 328 skasowanych; 24 kierowców, 10 zespołów (Bearman: Ferrari w rundzie 2, Haas w rundach 17 i 21).

### 3. Testy (`tests/` + `pytest`)
- 30 testów na sztucznych danych, bez sieci i bez bazy:
  - `test_transform.py` — konwersja czasów, reguły flagi tempa (1. okrążenie, pit stop, SC/VSC/żółta flaga, brak czasu, track limits), wymiary, wartości `None` dla MySQL, wyrównanie indeksu,
  - `test_load.py` — atrapa połączenia MySQL: liczba parametrów INSERT, mapowanie `team_id` / `compound_id`, statusy SUCCESS / FAILED w `etl_runs`, rollback przy błędzie,
  - `test_main.py` — CLI (`--round N | all`), pomijanie załadowanych rund, `--force`, kontynuacja po błędzie jednej rundy.

---

## Do zrobienia (Następne kroki)

1. **Kolejne sezony** — załadować 2025 (`--round all`) i sprawdzić zmianę zespołu (np. HAM → Ferrari).
2. **Warstwa analityczna (`sql/` + `notebooks/`)** — zapytania z funkcjami okna: degradacja opon na stincie, zysk z *undercut*, delta do lidera; notebook z wykresami tempa.
3. **Jakość danych** — rozważyć `IsAccurate` z FastF1 i odcinanie okrążeń > 107% mediany w flagze tempa.
4. **CI (GitHub Actions)** — uruchamianie `pytest` (i lintera) przy każdym pushu.
5. **Porządki** — `fastf1.Cache.enable_cache` jest przestarzałe (ostrzeżenie FastF1 3.10), `print` → `logging`, osobny plik z bezpośrednimi zależnościami zamiast pełnego `pip freeze`.
6. **Dokumentacja portfolio** — diagram architektury, przykładowe wyniki zapytań.
