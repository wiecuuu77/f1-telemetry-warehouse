import argparse
from src.extract import fetch_race_session
from src.transform import transform_session_data
from src.load import load_warehouse_data


def run_pipeline(year: int, round_number: int):
    race_id = int(f"{year}{round_number:02d}")
    print(
        f"=== START ETL PIPELINE: Sezon {year}, Runda {round_number} (race_id={race_id}) ==="
    )

    session = fetch_race_session(year, round_number)
    transformed = transform_session_data(session, race_id=race_id)
    load_warehouse_data(transformed)

    print("=== PIPELINE ZAKOŃCZONY SUKCESEM ===")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="F1 Telemetry & Strategy ETL Pipeline")
    parser.add_argument("--year", type=int, default=2024, help="Sezon F1 (np. 2024)")
    parser.add_argument("--round", type=int, default=1, help="Numer rundy (np. 1)")
    args = parser.parse_args()

    run_pipeline(args.year, args.round)
