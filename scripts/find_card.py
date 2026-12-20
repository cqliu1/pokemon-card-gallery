#!/usr/bin/env python3
"""Answer "do I already own this card?" from data/collection.db.

Examples:
  python3 scripts/find_card.py charizard
  python3 scripts/find_card.py pikachu --set "Base Set"
  python3 scripts/find_card.py --number 58/102
  python3 scripts/find_card.py --dex 25
  python3 scripts/find_card.py --missing --gen 3 --no-mega
  python3 scripts/find_card.py --summary

Standard library only. The database is opened read-only.
"""
import argparse
import sqlite3
import sys
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "collection.db"

SUMMARY_LABELS = {
    "total_cards": "Total cards (copies)",
    "unique_cards": "Unique cards",
    "est_total_value_usd": "Est. value (USD)",
    "cards_worth_20_plus": "Copies worth $20+",
    "needs_confirmation": "Needs confirmation",
    "pokedex_missing_species_and_regional": "Pokedex missing (species + regional)",
    "pokedex_missing_incl_mega": "Pokedex missing (incl. Mega)",
}

CARD_HEADERS = ["Name", "Set", "Number", "Printing", "Language", "Qty", "Est. value", "Photo"]


def connect():
    if not DB_PATH.exists():
        sys.exit(f"Database not found: {DB_PATH}")
    # mode=ro: SQLite refuses any write on this connection.
    return sqlite3.connect(f"{DB_PATH.as_uri()}?mode=ro", uri=True)


def money(value):
    return "-" if value is None else f"${value:,.2f}"


def print_table(headers, rows):
    widths = [len(h) for h in headers]
    for row in rows:
        widths = [max(w, len(str(v))) for w, v in zip(widths, row)]
    print("  ".join(h.ljust(w) for h, w in zip(headers, widths)))
    print("  ".join("-" * w for w in widths))
    for row in rows:
        print("  ".join(str(v).ljust(w) for v, w in zip(row, widths)))


def show_cards(rows):
    """rows: (name, set_name, card_number, printing, language, qty, est_value_usd, photo_id, pocket)."""
    if not rows:
        print("No matches.")
        return
    table = []
    copies = 0
    total = 0.0
    for name, set_name, number, printing, language, qty, value, photo, pocket in rows:
        qty = qty or 0
        copies += qty
        total += qty * (value or 0)
        photo_cell = f"{photo} #{pocket}" if pocket is not None else (photo or "-")
        table.append([name, set_name or "-", number or "-", printing or "-",
                      language or "-", qty, money(value), photo_cell])
    print_table(CARD_HEADERS, table)
    print()
    noun = "match" if len(rows) == 1 else "matches"
    print(f"{len(rows)} {noun}, {copies} copies, est. {money(total)}")


CARD_COLUMNS = ("name, set_name, card_number, printing, language, qty, "
                "est_value_usd, photo_id, pocket")


def search(conn, args):
    rows = conn.execute(
        f"SELECT {CARD_COLUMNS} FROM cards ORDER BY name, set_name, card_number"
    ).fetchall()
    query = args.query.casefold() if args.query else None
    wanted_set = args.set.casefold() if args.set else None
    wanted_number = args.number.casefold() if args.number else None

    matches = []
    for row in rows:
        name, set_name, number = row[0], row[1] or "", row[2] or ""
        if query and not any(query in field.casefold() for field in (name, set_name, number)):
            continue
        if wanted_set and wanted_set not in set_name.casefold():
            continue
        if wanted_number and wanted_number not in number.casefold():
            continue
        matches.append(row)
    show_cards(matches)


def by_dex(conn, number):
    rows = conn.execute(
        f"SELECT {CARD_COLUMNS} FROM cards WHERE pokedex_no = ? "
        "ORDER BY name, set_name, card_number",
        (number,),
    ).fetchall()
    show_cards(rows)


def missing(conn, args):
    sql = "SELECT pokedex_no, name, generation, kind FROM missing_pokedex WHERE 1=1"
    params = []
    if args.gen is not None:
        sql += " AND generation = ?"
        params.append(args.gen)
    if args.no_mega:
        sql += " AND kind <> 'mega'"
    rows = conn.execute(sql, params).fetchall()
    table = [[no, name, gen if gen is not None else "-", kind] for no, name, gen, kind in rows]
    if table:
        print_table(["No.", "Name", "Gen", "Kind"], table)
        print()
    print(f"{len(rows)} Pokedex entries not yet owned")


def summary(conn):
    cursor = conn.execute("SELECT * FROM summary")
    values = cursor.fetchone()
    for column, value in zip([d[0] for d in cursor.description], values):
        label = SUMMARY_LABELS.get(column, column)
        if column == "est_total_value_usd":
            value = money(value)
        print(f"{label:<40} {value}")


def build_parser():
    p = argparse.ArgumentParser(
        description="Check whether the Pokemon card collection already has a card.")
    p.add_argument("query", nargs="?",
                   help="text to match in card name, set name or card number")
    p.add_argument("--set", help="only cards whose set name contains this text")
    p.add_argument("--number", help="only cards whose printed number contains this text, e.g. 58/102")
    p.add_argument("--dex", type=int, metavar="N", help="all cards of National Pokedex number N")
    p.add_argument("--missing", action="store_true", help="list Pokedex entries you do not own")
    p.add_argument("--gen", type=int, help="with --missing: only this generation")
    p.add_argument("--no-mega", action="store_true", help="with --missing: leave out Mega Evolutions")
    p.add_argument("--summary", action="store_true", help="show collection statistics")
    return p


def main():
    parser = build_parser()
    args = parser.parse_args()
    if (args.gen is not None or args.no_mega) and not args.missing:
        parser.error("--gen and --no-mega only work with --missing")

    conn = connect()
    if args.summary:
        summary(conn)
    elif args.missing:
        missing(conn, args)
    elif args.dex is not None:
        by_dex(conn, args.dex)
    elif args.query or args.set or args.number:
        search(conn, args)
    else:
        parser.print_help()
        return 1
    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
