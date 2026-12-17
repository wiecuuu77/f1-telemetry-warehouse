# F1 Telemetry & Race Strategy Warehouse

[![CI](https://github.com/wiecuuu77/f1-telemetry-warehouse/actions/workflows/ci.yml/badge.svg)](https://github.com/wiecuuu77/f1-telemetry-warehouse/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![MySQL 8.0](https://img.shields.io/badge/MySQL-8.0-blue)

🇬🇧 [English version](README.md)

Hurtownia danych o strategii wyścigowej Formuły 1. Potok ETL w Pythonie pobiera dane każdego okrążenia z biblioteki [FastF1](https://github.com/theOehrly/Fast-F1), czyści je i ładuje do modelu gwiazdy w MySQL (Docker). Na hurtowni działa warstwa analityczna w SQL, która odpowiada na pytania o strategię: jak szybko zużywają się opony, kto najlepiej o nie dba, czy opłaca się undercut, jak zmieniała się strata do zwycięzcy i jak sezon 2025 wypada na tle 2024.

**Dwa sezony w hurtowni:** 48 wyścigów · 53 295 okrążeń · 45 001 czystych okrążeń tempa · 1 591 pit stopów · 1 979 przeanalizowanych stintów · 7 471 próbek pogody.

![Imola 2024: strata do zwycięzcy okrążenie po okrążeniu](docs/images/gap_to_winner_imola.png)

> Tytuły i opisy wykresów są po angielsku.

---

## Spis treści

- [Najważniejsze wyniki](#najważniejsze-wyniki)
- [Architektura](#architektura)
- [Model danych](#model-danych)
- [Uruchomienie](#uruchomienie)
- [Warstwa analityczna](#warstwa-analityczna)
- [Decyzje projektowe i jakość danych](#decyzje-projektowe-i-jakość-danych)
- [Testy i CI](#testy-i-ci)
- [Struktura projektu](#struktura-projektu)
- [Ograniczenia](#ograniczenia)
- [Co dalej](#co-dalej)

---

## Najważniejsze wyniki

**Sezon 2024**

| Pytanie | Odpowiedź |
|---|---|
| Gdzie opony zużywały się najszybciej? | Las Vegas (179 ms na okrążenie opony, po korekcie o paliwo) i Chiny (154), mieszanka pośrednia |
| Kto najlepiej dbał o opony? | RB: −13,2 ms/okrążenie względem stawki w suchych wyścigach. Najsłabiej Alpine: +8,0 |
| Czy temperatura toru napędza zużycie opon? | Nie: najzimniejszy wyścig (Las Vegas, 17 °C) miał największą degradację, a w obrębie wyścigu nie ma spójnego efektu |
| Czy undercut działa? | W 43% pojedynków przy zielonej fladze, średnio +2,6 s dla atakującego |
| Jak wyrównany był sezon? | 7 różnych zwycięzców, połowa wyścigów rozstrzygnięta przewagą poniżej 7 s |

**Sezon 2025 na tle 2024**

| Pytanie | Odpowiedź |
|---|---|
| Jak Hamilton wypadł w pierwszym sezonie w Ferrari? | Leclerc kończył przed nim w 20 z 24 wyścigów i był średnio o ok. 0,28 s na czyste okrążenie szybszy w tempie wyścigowym |
| Czy dbanie o opony to stała cecha zespołu? | Raczej nie: McLaren przeskoczył ze środka stawki (+0,5) na pierwsze miejsce (−9,2). Stałe są tylko skrajności: Racing Bulls (wcześniej RB) w czołówce i Alpine na końcu w obu sezonach |
| Czy undercut stał się łatwiejszy? | Nie, trudniejszy: w 2025 udawał się w 37% pojedynków przy zielonej fladze (w 2024 w 43%), średnio +1,9 s (wcześniej +2,6 s) |
| Jak wyrównany był sezon? | 4 różnych zwycięzców (Verstappen 8, Norris 7, Piastri 7, Russell 2), mediana przewagi zwycięzcy 5,8 s |
| Jak wyrównana była walka o tytuł? | Trzech kierowców w 13 punktach: Norris 394, Verstappen 389, Piastri 381 (oficjalne wyniki po karach, bez sprintów). Piastri prowadził w punktach od 9. do 19. rundy |

Wyniki zgadzają się z rzeczywistymi, np. Verstappen wygrał w Bahrajnie przewagą 22,457 s, a na Imoli 0,725 s.

<table>
  <tr>
    <td><img src="docs/images/degradation_by_track.png" alt="Degradacja mieszanki MEDIUM według toru"></td>
    <td><img src="docs/images/tyre_management_by_team.png" alt="Zarządzanie oponami według zespołu"></td>
  </tr>
  <tr>
    <td><img src="docs/images/undercut_success_by_team.png" alt="Skuteczność undercutu według zespołu"></td>
    <td><img src="docs/images/winning_margins.png" alt="Przewaga zwycięzcy w każdym wyścigu"></td>
  </tr>
  <tr>
    <td><img src="docs/images/track_temp_vs_degradation.png" alt="Temperatura toru a degradacja opon"></td>
    <td><img src="docs/images/tyre_management_2024_vs_2025.png" alt="Dbanie o opony według zespołu, 2024 i 2025"></td>
  </tr>
  <tr>
    <td><img src="docs/images/teammate_battles_2025.png" alt="Pojedynki z partnerem z zespołu w 2025"></td>
    <td><img src="docs/images/title_fight_2025.png" alt="Walka o tytuł 2025, punkty narastająco"></td>
  </tr>
</table>

Wszystkie wykresy z opisami: [`notebooks/f1_strategy_analysis.ipynb`](notebooks/f1_strategy_analysis.ipynb).

---

## Architektura

```mermaid
flowchart LR
    API["FastF1 API<br/>dane okrążeń, pogoda,<br/>komunikaty Race Control"] --> E["extract.py<br/>pobranie sesji + cache"]
    E --> T["transform.py<br/>czyszczenie, ms, flagi"]
    T --> L["load.py<br/>UPSERT + log etl_runs"]
    L --> DB[("MySQL 8.0<br/>model gwiazdy")]
    DB --> V["sql/views.sql<br/>widoki analityczne"]
    V --> Q["query.py<br/>zapytania sql/analysis"]
    V --> N["notebook<br/>wykresy"]
    CLI["main.py<br/>--year, --round N lub all"] -.-> E
```

| Warstwa | Technologia | Rola |
|---|---|---|
| Źródło | FastF1 3.10 | Czasy okrążeń i sektorów, opony, pozycje, pit stopy, track limits, pogoda, oficjalne wyniki |
| ETL | Python 3.12, pandas | Ekstrakcja z cache, czyszczenie, idempotentne ładowanie |
| Hurtownia | MySQL 8.0 w Dockerze | Model gwiazdy, widoki analityczne, log uruchomień |
| Analiza | SQL (CTE, funkcje okna), Jupyter, matplotlib | Degradacja, pogoda, undercut, straty czasowe, wykresy |
| Jakość | pytest, ruff, GitHub Actions | 50 testów bez sieci i bazy, linter, CI na każdym PR |

---

## Model danych

```mermaid
erDiagram
    dim_races ||--o{ fact_laps : "race_id"
    dim_drivers ||--o{ fact_laps : "driver_code"
    dim_teams ||--o{ fact_laps : "team_id"
    dim_compounds ||--o{ fact_laps : "compound_id"
    dim_races ||--o{ fact_weather : "race_id"
    dim_races ||--o{ fact_results : "race_id"
    dim_drivers ||--o{ fact_results : "driver_code"
    dim_races ||--o{ etl_runs : "race_id"

    fact_laps {
        bigint lap_id PK
        int race_id FK
        varchar driver_code FK
        int team_id FK
        int compound_id FK
        int lap_number
        int stint_number
        int tyre_life
        int lap_time_ms
        int position
        int lap_end_session_ms
        bool is_pit_in_lap
        bool is_deleted
        bool is_valid_pace_lap
    }
    fact_results {
        int race_id PK
        varchar driver_code PK
        int team_id FK
        int grid_position
        int finish_position
        varchar classified_position
        varchar status
        decimal points
        bool points_estimated
        int gap_to_winner_ms
    }
    fact_weather {
        int race_id PK
        int session_time_ms PK
        decimal air_temp_c
        decimal track_temp_c
        decimal humidity_pct
        bool is_raining
        decimal wind_speed_ms
    }
    dim_races {
        int race_id PK
        int season
        int round_number
        varchar grand_prix_name
        date race_date
    }
    dim_drivers {
        varchar driver_code PK
        varchar full_name
    }
    dim_teams {
        int team_id PK
        varchar team_name
    }
    dim_compounds {
        int compound_id PK
        varchar compound_name
    }
    etl_runs {
        int run_id PK
        int race_id
        varchar status
        int rows_loaded
    }
```

- **Ziarno tabeli faktów:** jedno okrążenie jednego kierowcy w jednym wyścigu, unikalne po `(race_id, driver_code, lap_number)`.
- **`race_id` = rok × 100 + runda**, np. `202401`, czyli czytelny klucz naturalny.
- **Pogoda** (`fact_weather`): jedna próbka mniej więcej co minutę sesji. `session_time_ms` to ten sam zegar sesji co `fact_laps.lap_end_session_ms`, więc pogodę można dopasować do okrążeń i stintów po czasie.
- Pełny schemat: [`docker/init.sql`](docker/init.sql). Widoki: [`sql/views.sql`](sql/views.sql).

---

## Uruchomienie

Wymagania: Docker, Python 3.12.

```bash
git clone https://github.com/wiecuuu77/f1-telemetry-warehouse.git
cd f1-telemetry-warehouse
cp .env.example .env              # uzupełnij hasła; opcjonalnie konto F1 (patrz niżej)
docker compose up -d              # MySQL 8.0 na porcie 3307, schemat i widoki tworzą się same
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Ładowanie danych:

```bash
python main.py --year 2024 --round 1      # jeden wyścig
python main.py --year 2024 --round all    # wszystkie rozegrane wyścigi sezonu
python main.py --year 2025 --round all
```

`--round all` pomija wyścigi, które mają już udane ładowanie w `etl_runs`. `--force` przeładowuje wszystko. Błąd jednego wyścigu nie przerywa pozostałych, a na końcu jest podsumowanie. Pierwsze pobranie sezonu trwa kilkanaście minut, kolejne korzystają z cache.

**Konto F1 (opcjonalne):** z `F1_USERNAME` / `F1_PASSWORD` w `.env` FastF1 pobiera komunikaty Race Control, dzięki czemu okrążenia skasowane za track limits są oznaczane i wykluczane z analiz tempa. Bez konta potok działa, tylko bez tej informacji.

Analizy i notebook:

```bash
python query.py sql/analysis/02_tyre_management_by_team.sql
python query.py sql/analysis/05_race_gap_to_leader.sql --race 202407
pip install -r requirements-dev.txt && jupyter notebook notebooks/f1_strategy_analysis.ipynb
```

<details>
<summary>Aktualizacja istniejącej bazy po zmianie schematu</summary>

`docker/init.sql` i `sql/views.sql` wykonują się tylko przy pierwszym starcie pustego wolumenu. Istniejącą bazę aktualizuje się bez kasowania danych:

```bash
python query.py --apply docker/migrations/001_lap_position_and_pits.sql
python query.py --apply docker/migrations/002_weather.sql
python query.py --apply docker/migrations/003_results.sql
python query.py --apply sql/views.sql
python main.py --year 2024 --round all --force
```

`docker compose down -v` kasuje całą bazę, więc używaj go tylko wtedy, gdy chcesz zacząć od zera.
</details>

---

## Warstwa analityczna

**Widoki** ([`sql/views.sql`](sql/views.sql)):

| Widok | Co liczy |
|---|---|
| `v_stint_degradation` | Degradacja opon na stincie: nachylenie regresji liniowej czasu okrążenia względem wieku opony, liczone w czystym SQL z sum, z korektą o spalanie paliwa dla każdego wyścigu |
| `v_gap_to_leader` | Strata do lidera na końcu każdego okrążenia (różnica czasu sesji) |
| `v_pit_stops` | Pit stopy z pozycją i czasem przed zjazdem oraz zmianą mieszanki |
| `v_undercuts` | Pojedynki undercut: strata przed i po, zysk czasu, czy się udało |
| `v_race_conditions` | Pogoda w trakcie wyścigu (temperatura powietrza i toru, udział próbek z deszczem), udział okrążeń na oponach deszczowych i flaga `is_wet_race` |
| `v_driver_race_pace` | Średnie tempo kierowcy na mieszance |

**Zapytania** ([`sql/analysis/`](sql/analysis/)), uruchamiane przez `query.py`:

| Plik | Pytanie |
|---|---|
| `01_tyre_degradation_by_track.sql` | Na których torach opony zużywają się najszybciej? |
| `02_tyre_management_by_team.sql` | Który zespół najlepiej dba o opony (względem stawki, funkcja okna)? |
| `03_undercut_attempts.sql` | Najskuteczniejsze undercuty sezonu |
| `04_undercut_success_by_team.sql` | Jak często undercut działa, według zespołu |
| `05_race_gap_to_leader.sql` | Przebieg wybranego wyścigu: strata do lidera co 10 okrążeń |
| `06_season_winning_margins.sql` | Oficjalni zwycięzcy, przewaga nad P2, okrążenia na prowadzeniu oraz zwycięzca na torze, jeśli był inny |
| `07_track_temperature_vs_degradation.sql` | Czy temperatura toru tłumaczy degradację? Korelacja między wyścigami i w obrębie wyścigu |
| `08_teammate_battles.sql` | Pojedynki z partnerem z zespołu: wyścigi ukończone wyżej (oficjalny wynik) i średnia różnica tempa wyścigowego |
| `09_driver_standings.sql` | Klasyfikacja kierowców z wyników wyścigów: punkty, zwycięstwa, podia, nieklasyfikowania, zdobyte pozycje |
| `10_constructor_standings.sql` | Klasyfikacja konstruktorów: punkty, zwycięstwa, dublety |

Każda analiza zwraca kolumnę `season`, więc jedno zapytanie obejmuje wszystkie załadowane sezony.

<details>
<summary>Jak liczona jest degradacja opon</summary>

Dla każdego stintu (min. 8 czystych okrążeń) liczone jest nachylenie prostej regresji czasu okrążenia względem wieku opony:

`slope = (n·Σxy − Σx·Σy) / (n·Σx² − (Σx)²)`

Wynik to liczba milisekund, o którą każde kolejne okrążenie na tej oponie jest wolniejsze. MySQL nie ma funkcji regresji, więc wzór jest zapisany wprost na agregatach.

**Korekta o paliwo.** W trakcie stintu bolid spala paliwo i robi się lżejszy, więc jedzie szybciej, co maskuje część zużycia opony. W obrębie stintu numer okrążenia i wiek opony rosną razem o 1, więc regresja nie potrafi rozdzielić tych dwóch efektów. Zamiast tego widok dodaje do nachylenia stały efekt paliwa dla danego wyścigu: ok. 110 kg paliwa rozłożone na dystans wyścigu, po ok. 30 ms na kg.

`deg_ms_per_lap = deg_raw_ms_per_lap + 110 / okrążenia_wyścigu × 30`

To ok. 42 ms na okrążenie w Monako (78 okrążeń) i ok. 75 ms w Spa (44 okrążenia). Surowe nachylenie i efekt paliwa zostają w osobnych kolumnach.

![Degradacja na przykładzie jednego stintu](docs/images/stint_degradation_example.png)
</details>

---

## Decyzje projektowe i jakość danych

- **Idempotentne ładowanie.** `INSERT ... ON DUPLICATE KEY UPDATE` na kluczu unikalnym okrążenia: ponowne uruchomienie nadpisuje dane bez duplikatów. Każde uruchomienie trafia do `etl_runs` ze statusem RUNNING / SUCCESS / FAILED, a przy błędzie transakcja jest wycofywana.
- **Zespół przy okrążeniu, nie przy kierowcy.** Kierowcy zmieniają zespoły, czasem w trakcie sezonu. Bearman w 2024 jechał w Ferrari (runda 2) i w Haasie (rundy 17 i 21) i w hurtowni ma poprawnie oba.
- **Flaga czystego tempa** (`is_valid_pace_lap`) wyklucza 1. okrążenie, wjazd i wyjazd z alei serwisowej, okrążenia pod SC, VSC i żółtą flagą, okrążenia bez czasu i okrążenia skasowane za track limits.
- **Odstające okrążenia w degradacji.** Pojedyncze bardzo wolne okrążenie potrafiło odwrócić nachylenie całego stintu (np. −3960 ms/okrążenie). Okrążenia wolniejsze o ponad 5% od najszybszego w stincie są pomijane. Ta poprawka zmieniła ranking zespołów (wcześniej na czele był McLaren z −27).
- **Degradacja skorygowana o paliwo.** Bez korekty 26 z 57 średnich (wyścig × mieszanka) wychodziło ujemnych („opony robią się szybsze”). Po korekcie zostało 9: mokre lub przesychające wyścigi (Kanada, São Paulo), Katar, Monako i −2 w Baku. Ranking zespołów się nie zmienia, bo porównuje stinty w obrębie tego samego wyścigu.
- **Mokre wyścigi oznaczane z danych, nie ręcznie.** `v_race_conditions` oznacza wyścig jako mokry, gdy co najmniej 5% okrążeń przejechano na oponach przejściowych lub deszczowych albo padało w co najmniej 10% próbek pogody. Daje to dokładnie rzeczywiste mokre wyścigi: Kanadę, Wielką Brytanię i São Paulo w 2024 oraz Australię, Wielką Brytanię i Belgię w 2025. Pierwsza wersja z progiem 5% deszczu błędnie oznaczała Miami 2025 (deszcz w 5,6% próbek, nikt nie zmienił opon na deszczowe). Wykres degradacji i ranking zespołów pomijają te wyścigi. Bez nich ranking zespołów się zmienia: na czoło wychodzi RB (−13,2), a Ferrari spada na trzecie miejsce (−7,5).
- **Oficjalne wyniki, sprawdzone z rzeczywistością.** `fact_results` przechowuje klasyfikację po karach: Belgia 2024 to zwycięstwo Hamiltona (Russell zdyskwalifikowany; `06` pokazuje go nadal jako zwycięzcę na torze), a w Las Vegas 2025 oba McLareny są zdyskwalifikowane. Dla czterech wyścigów 2025 (Austria, Wielka Brytania, Belgia, Singapur) źródło ma tylko kolejność na mecie, bez statusu, punktów i okrążeń. Transformacja uzupełnia te braki z danych okrążeń: liczba okrążeń z `fact_laps`, sklasyfikowany, jeśli przejechał co najmniej 90% dystansu zwycięzcy (jak w regulaminie), punkty z tabeli 25-18-15…, oznaczone flagą `points_estimated`. Kolejność i lista kierowców, którzy nie ukończyli, zgadzają się z rzeczywistymi wynikami. Pierwsza wersja zostawiała w tych wyścigach 0 punktów, przez co w 2025 Verstappen wyprzedzał Norrisa.
- **Definicja undercutu.** Liczą się tylko realne pojedynki: obrońca najwyżej 5 s przed atakującym i zjeżdżający 1–5 okrążeń później. Zyski powyżej 30 s (wolny pit stop rywala, awaria) są pomijane jako anomalie.
- **Wartości `None` zamiast `NaN`.** Wszystkie braki są zamieniane na `None` przed zapisem do MySQL. Testy wyłapały, że w pandas 3 konwersja czasów zwracała `float` i `NaN` zamiast `int` i `None`.

---

## Testy i CI

```bash
pip install -r requirements-dev.txt
ruff check .
pytest
```

- **41 testów** na sztucznych danych w formacie FastF1, bez sieci i bez bazy, w mniej niż sekundę:
  - transformacja: każda reguła flagi tempa osobno, konwersja czasów, wymiary, wyrównanie indeksu, próbki pogody, oficjalne wyniki (straty, dyskwalifikacje, wyścigi bez klasyfikacji w źródle);
  - ładowanie na atrapie połączenia MySQL: liczba parametrów, mapowanie kluczy, wiersze pogody i wyników, sesje bez pogody, SUCCESS / FAILED, rollback;
  - CLI: `--round all`, pomijanie załadowanych wyścigów, `--force`, kontynuacja po błędzie;
  - dzielenie skryptów SQL.
- **GitHub Actions** ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)): `ruff check` i `pytest` na Pythonie 3.12 przy każdym pushu do `main` i każdym PR.

---

## Struktura projektu

```
├── main.py                       # CLI potoku ETL (--year, --round N | all, --force)
├── query.py                      # uruchamianie zapytań i skryptów SQL
├── src/
│   ├── extract.py                # pobieranie sesji z FastF1 (cache, Race Control)
│   ├── transform.py              # czyszczenie, flagi, tabele wymiarów i faktów
│   └── load.py                   # idempotentny zapis do MySQL + etl_runs
├── docker/
│   ├── init.sql                  # schemat hurtowni
│   └── migrations/               # aktualizacje istniejącej bazy
├── sql/
│   ├── views.sql                 # widoki analityczne
│   └── analysis/                 # zapytania 01–06
├── notebooks/
│   ├── f1_strategy_analysis.ipynb  # 2024 szczegółowo + porównanie z 2025
│   └── build_notebook.py         # generuje notebook
├── docs/images/                  # wykresy zapisywane przez notebook
├── tests/                        # pytest: transform, load, CLI, SQL
├── docker-compose.yml            # MySQL 8.0 (port 3307)
└── .github/workflows/ci.yml      # lint + testy
```

---

## Ograniczenia

- **Korekta o paliwo jest szacunkiem.** Zakłada tę samą ilość paliwa na starcie i ten sam koszt kilograma dla każdego bolidu i toru. W rzeczywistości te wartości się różnią, więc liczby bezwzględne są przybliżone; porównania w obrębie wyścigu nie są tym dotknięte.
- **Pogoda dla całego toru, nie dla zakrętu.** FastF1 podaje odczyt jednej stacji pogodowej mniej więcej co minutę. Deszczu tylko na części toru ani lokalnych różnic temperatury nawierzchni nie widać.
- **Bez sprintów.** Ładowany jest tylko niedzielny wyścig, więc sumy punktów czołowych kierowców są o ok. 30–40 niższe od oficjalnych. Kolejność pierwszej trójki 2025 (Norris, Verstappen, Piastri) i tak się zgadza.
- **Małe próbki undercutu.** Od 6 do 16 prób na zespół, więc różnice między zespołami są orientacyjne.
- **Jeden sezon.** Hurtownia jest gotowa na kolejne, ale załadowany jest tylko 2024.

---

## Co dalej

Co jeszcze bym tu zrobił, od najbardziej wartościowego:

1. **Sprinty.** Załadować sesje sprintu (typ sesji w kluczu wyścigu albo osobny `dim_sessions`), żeby punkty zgadzały się z oficjalną klasyfikacją i dało się porównać tempo w sprincie i w wyścigu.
2. **Orkiestracja i harmonogram.** Uruchamiać potok automatycznie po każdym wyścigu, np. GitHub Actions z cronem albo Airflow / Dagster. Przy okazji zamienić `print` na `logging` i dodać powiadomienie o statusie FAILED w `etl_runs`.
3. **Testy SQL na prawdziwej bazie.** Kontener MySQL w CI (service container), który ładuje schemat i mały zestaw danych, a potem sprawdza widoki, np. że `v_undercuts` znajduje znany undercut. Teraz widoki są sprawdzane tylko ręcznie.
4. **Model danych pod skalę.** Partycjonowanie `fact_laps` po sezonie, opcjonalna tabela telemetrii (prędkość, gaz, hamulec co kilkadziesiąt ms) i rozważenie DuckDB / Parquet do analiz, a MySQL tylko do zapisu.
5. **Interaktywny dashboard.** Streamlit albo Evidence na widokach SQL: wybór wyścigu i kierowcy, strata do lidera z podpowiedziami po najechaniu, porównanie strategii.
6. **Drobne porządki.** Przestarzałe `fastf1.Cache.enable_cache` zamienić na nowe API, wydzielić bezpośrednie zależności z pełnego `pip freeze` i przypiąć wersje w `pyproject.toml`.
