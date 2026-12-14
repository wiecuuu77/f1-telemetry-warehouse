import argparse
from datetime import datetime, timezone

import fastf1

from src.extract import CACHE_DIR, fetch_race_session
from src.transform import transform_session_data
from src.load import get_loaded_race_ids, load_warehouse_data


def make_race_id(year: int, round_number: int) -> int:
    return year * 100 + round_number


def run_pipeline(year: int, round_number: int):
    race_id = make_race_id(year, round_number)
    print(
        f"=== START ETL PIPELINE: Sezon {year}, Runda {round_number} (race_id={race_id}) ==="
    )

    session = fetch_race_session(year, round_number)
    transformed = transform_session_data(session, race_id=race_id)
    load_warehouse_data(transformed)

    print("=== PIPELINE ZAKOŃCZONY SUKCESEM ===")


def completed_rounds(year: int) -> list[int]:
    """Numery rund sezonu, których wyścig już się odbył (bez testów przedsezonowych)."""
    fastf1.Cache.enable_cache(CACHE_DIR)
    schedule = fastf1.get_event_schedule(year, include_testing=False)
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    finished = schedule[schedule["Session5DateUtc"] < now_utc]
    return [int(r) for r in finished["RoundNumber"]]


def run_season(year: int, force: bool = False):
    """Ładuje wszystkie rozegrane rundy sezonu; błąd jednej rundy nie zatrzymuje reszty."""
    rounds = completed_rounds(year)
    already_loaded = set() if force else get_loaded_race_ids()

    loaded, skipped, failed = [], [], []
    for round_number in rounds:
        if make_race_id(year, round_number) in already_loaded:
            skipped.append(round_number)
            continue
        try:
            run_pipeline(year, round_number)
            loaded.append(round_number)
        except Exception as e:
            print(f"!!! Runda {round_number} nieudana: {type(e).__name__}: {e}")
            failed.append(round_number)

    print(f"\n=== SEZON {year}: {len(rounds)} rozegranych rund ===")
    print(f"Załadowane: {loaded or '-'}")
    print(f"Pominięte (już w bazie, użyj --force by przeładować): {skipped or '-'}")
    print(f"Nieudane: {failed or '-'}")
    if failed:
        raise SystemExit(1)


def parse_round(value: str):
    if value == "all":
        return value
    try:
        return int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("podaj numer rundy albo 'all'")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="F1 Telemetry & Strategy ETL Pipeline")
    parser.add_argument("--year", type=int, default=2024, help="Sezon F1 (np. 2024)")
    parser.add_argument(
        "--round",
        type=parse_round,
        default=1,
        help="Numer rundy (np. 1) albo 'all' dla wszystkich rozegranych rund sezonu",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Przy --round all: przeładuj także rundy, które są już w bazie",
    )
    args = parser.parse_args()

    if args.round == "all":
        run_season(args.year, force=args.force)
    else:
        run_pipeline(args.year, args.round)
