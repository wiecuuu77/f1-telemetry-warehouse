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
- Załadowane wyścigi (z kontem F1, więc z oznaczeniem track limits):
  - **GP Bahrajnu 2024** — 1129 okrążeń, 988 czystych okrążeń tempa, 20 skasowanych,
  - **GP Arabii Saudyjskiej 2024** — 901 okrążeń, 786 czystych okrążeń tempa, 16 skasowanych.

---

## Do zrobienia (Następne kroki)

1. **Testy jednostkowe (`tests/`)** — `pytest` dla `transform.py` (`timedelta_to_ms`, `compute_valid_pace_flag`) na małych, sztucznych DataFrame'ach, bez sieci.
2. **Kolejne sezony** — załadować 2025 (`--round all`) i sprawdzić zmianę zespołu (np. HAM → Ferrari).
3. **Warstwa analityczna (`sql/` + `notebooks/`)** — zapytania z funkcjami okna: degradacja opon na stincie, zysk z *undercut*, delta do lidera; notebook z wykresami tempa.
4. **Jakość danych** — rozważyć `IsAccurate` z FastF1 i odcinanie okrążeń > 107% mediany w flagze tempa.
5. **CI (GitHub Actions)** — lint + testy przy każdym pushu.
6. **Porządki** — `fastf1.Cache.enable_cache` jest przestarzałe (ostrzeżenie FastF1 3.10), `print` → `logging`, osobny plik z bezpośrednimi zależnościami zamiast pełnego `pip freeze`.
7. **Dokumentacja portfolio** — diagram architektury, przykładowe wyniki zapytań.
