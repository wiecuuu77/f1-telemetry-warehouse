# F1 Telemetry & Race Strategy Warehouse

Projekt hurtowni danych oraz modułowego potoku ETL opartego na telemetrii Formuły 1 (`Fast-F1`), zaprojektowanego w modelu gwiazdy (Star Schema) w bazie MySQL uruchamianej w kontenerze Docker.

---

## Status prac (Zrealizowano)

### 1. Infrastruktura i hurtownia danych (Docker + MySQL)
- **Utworzono** `docker-compose.yml` z usługą MySQL 8.0, trwałym wolumenem `mysql_data` oraz automatycznym wykonywaniem schematu `docker/init.sql`.
- **Zaprojektowano i utworzono** model gwiazdy (Star Schema):
  - tabele wymiarów: `dim_races`, `dim_drivers`, `dim_compounds`,
  - tabela faktów: `fact_laps` (z ograniczeniem unikalności `UNIQUE KEY` pod idempotentny zapis),
  - tabela audytowa: `etl_runs`,
  - widok analityczny: `v_driver_race_pace`.
- **Rozdzielono** konfigurację na publiczny szablon `.env.example` oraz lokalny plik `.env` (wykluczony z Gita przez `.gitignore`), przekierowując port bazy na `3307:3306`.

### 2. Środowisko wykonawcze Pythona
- **Skonfigurowano** środowisko wirtualne `.venv` na bazie Pythona 3.12 (z obsługą nowoczesnego OpenSSL wymaganego przez serwery F1).
- **Zainstalowano i zapisano** zależności w `requirements.txt` (`fastf1`, `pandas`, `mysql-connector-python`, `python-dotenv`).

### 3. Modułowy silnik ETL (`src/` + `main.py`)
- **Dodano** `src/extract.py` — pobieranie danych sesji wyścigowych z `Fast-F1` (z uwierzytelnianiem kontem F1) oraz lokalne buforowanie w `cache/`.
- **Dodano** `src/transform.py` — czyszczenie danych, konwersję `Timedelta` na milisekundy (`int`), mapowanie braków na `None` oraz wyznaczanie flagi `is_valid_pace_lap`.
- **Dodano** `src/load.py` — idempotentne ładowanie wymiarów i faktów (`INSERT ... ON DUPLICATE KEY UPDATE`), wymuszenie czystego sterownika `use_pure=True` oraz logowanie statusu wykonania w `etl_runs`.
- **Utworzono** `main.py` z interfejsem CLI (`--year`, `--round`) i załadowano pierwszy pełny wyścig (**GP Bahrajnu 2024** — 1129 okrążeń).

---

## Do zrobienia (Następne kroki)

1. **Synchronizacja z GitHubem (`origin/main`)** — pobranie początkowego commita ze zdalnego repozytorium (`git pull origin main --rebase`) i wypchnięcie aktualnego kodu.
2. **Warstwa analityczna i wizualizacja (`notebooks/` + SQL)** — napisanie zaawansowanych zapytań SQL (funkcje okna: degradacja opon na stincie, zysk z *undercut*, delta do lidera) oraz notebooka z wykresami tempa wyścigowego.
3. **Zasilenie kolejnych rund** — załadowanie dodatkowych wyścigów sezonu 2024 w celu analiz porównawczych między torami.
4. **Testy jednostkowe i CI/CD (`tests/` + GitHub Actions)** — dodanie testów w `pytest` dla warstwy `transform.py` oraz automatycznego pipeline'u na GitHubie.
5. **Finalna dokumentacja portfolio** — rozbudowa `README.md` o diagram architektury, instrukcję uruchomienia krok po kroku oraz przykładowe wyniki zapytań.
