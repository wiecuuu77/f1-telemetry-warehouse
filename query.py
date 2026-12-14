"""Uruchamianie plików SQL na hurtowni.

    python query.py sql/analysis/01_tyre_degradation_by_track.sql
    python query.py sql/analysis/05_race_gap_to_leader.sql --race 202401
    python query.py --apply sql/views.sql          # migracje, widoki (wiele instrukcji)
"""

import argparse
import re
from pathlib import Path

import pandas as pd

from src.load import get_db_connection


def split_statements(sql: str) -> list[str]:
    """Dzieli skrypt na instrukcje; usuwa komentarze `--`, żeby `;` w nich nie przeszkadzał."""
    without_comments = re.sub(r"--[^\n]*", "", sql)
    return [stmt.strip() for stmt in without_comments.split(";") if stmt.strip()]


def apply_script(path: Path):
    statements = split_statements(path.read_text(encoding="utf-8"))
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        for statement in statements:
            cursor.execute(statement)
        conn.commit()
    finally:
        conn.close()
    print(f"[SQL] Wykonano {len(statements)} instrukcji z {path}")


def run_query(path: Path, race_id: int | None = None) -> pd.DataFrame:
    """Wykonuje pojedyncze zapytanie SELECT; `@race_id` w pliku dostaje wartość z --race."""
    statements = split_statements(path.read_text(encoding="utf-8"))
    if len(statements) != 1:
        raise SystemExit(f"{path}: oczekiwano jednego zapytania, jest {len(statements)}")

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SET @race_id = %s", (race_id,))
        cursor.execute(statements[0])
        columns = [col[0] for col in cursor.description]
        return pd.DataFrame(cursor.fetchall(), columns=columns)
    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Uruchamianie plików SQL na hurtowni F1")
    parser.add_argument("file", type=Path, help="Plik .sql")
    parser.add_argument("--apply", action="store_true", help="Wykonaj skrypt (wiele instrukcji)")
    parser.add_argument("--race", type=int, help="race_id dla zapytań z @race_id, np. 202401")
    args = parser.parse_args()

    if args.apply:
        apply_script(args.file)
    else:
        result = run_query(args.file, args.race)
        with pd.option_context("display.max_rows", 200, "display.width", 200):
            print(result.to_string(index=False) if len(result) else "(brak wyników)")
