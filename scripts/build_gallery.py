"""Rebuild the gallery's data and sprite sheets from the collection database.

Run this after changing data/collection.db. It regenerates:
  - gallery/cards.json   (one compact JSON entry per card, read by gallery/index.html)
  - gallery/sp/s{N}.jpg  (sprite sheets, 80 cards per sheet, each cell 270x360 px,
                          cropped from the binder photos in gallery/photos/)

Usage (from the repository root):
    python3 scripts/build_gallery.py
"""

import json
import math
import sqlite3
from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parent.parent
DB_PATH = REPO / "data" / "collection.db"
CARDS_JSON = REPO / "gallery" / "cards.json"
PHOTO_DIR = REPO / "gallery" / "photos"
SP_DIR = REPO / "gallery" / "sp"

PER_SHEET = 80
COLS = 10
FULL_ROWS = 8
CELL_W, CELL_H = 270, 360


def load_cards():
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute("SELECT * FROM cards ORDER BY rowid")]
    finally:
        con.close()


def sheet_rows(sheet_index, total_cards):
    """Rows for a sheet: full sheets have FULL_ROWS, the last one fits its cards."""
    on_sheet = min(PER_SHEET, total_cards - sheet_index * PER_SHEET)
    if on_sheet >= PER_SHEET:
        return FULL_ROWS
    return math.ceil(on_sheet / COLS)


def build_entries(cards):
    total = len(cards)
    entries = []
    for i, c in enumerate(cards):
        sp = i // PER_SHEET
        k = i % PER_SHEET
        sx = k % COLS
        sy = k // COLS
        photo_id = c["photo_id"]
        f = photo_id[4:] if photo_id and photo_id.startswith("IMG_") else photo_id
        entries.append({
            "id": c["id"],
            "n": c["name"],
            "s": c["set_name"] or "",
            "no": c["card_number"] or "",
            "r": c["rarity"] or "",
            "p": c["printing"] or "",
            "l": c["language"],
            "dx": c["pokedex_no"] if c["pokedex_no"] is not None else "",
            "v": c["est_value_usd"],
            "st": c["status"] or "",
            "u": c["price_url"] or "",
            "ph": photo_id,
            "pos": c["pocket"],
            "sp": sp,
            "sx": sx,
            "sy": sy,
            "rows": sheet_rows(sp, total),
            "b": [round(c["crop_x0"], 4), round(c["crop_y0"], 4),
                  round(c["crop_x1"], 4), round(c["crop_y1"], 4)],
            "f": f,
            "ar": c["aspect"],
            "nt": c["notes"] or "",
            "np": False,
            "q": c["qty"],
        })
    return entries


def write_cards_json(entries):
    CARDS_JSON.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(entries, ensure_ascii=False, separators=(",", ":"))
    CARDS_JSON.write_text(text, encoding="utf-8")


def render_sheets(entries):
    for old in SP_DIR.glob("*.jpg"):
        old.unlink()
    SP_DIR.mkdir(parents=True, exist_ok=True)

    photo_cache = {}

    def get_photo(f):
        if f not in photo_cache:
            img = Image.open(PHOTO_DIR / f"{f}.jpg")
            photo_cache[f] = img.convert("RGB")
        return photo_cache[f]

    sheet_count = math.ceil(len(entries) / PER_SHEET) if entries else 0
    for sp in range(sheet_count):
        group = [e for e in entries if e["sp"] == sp]
        rows = group[0]["rows"]
        sheet = Image.new("RGB", (COLS * CELL_W, rows * CELL_H), (0, 0, 0))
        for e in group:
            photo = get_photo(e["f"])
            W, H = photo.size
            x0, y0, x1, y1 = e["b"]
            box = (round(x0 * W), round(y0 * H), round(x1 * W), round(y1 * H))
            cell = photo.crop(box).resize((CELL_W, CELL_H), Image.LANCZOS)
            sheet.paste(cell, (e["sx"] * CELL_W, e["sy"] * CELL_H))
        sheet.save(SP_DIR / f"s{sp}.jpg", "JPEG", quality=80, optimize=True,
                   progressive=True, exif=b"", icc_profile=None)
        sheet.close()
    for img in photo_cache.values():
        img.close()
    return sheet_count


def main():
    cards = load_cards()
    entries = build_entries(cards)
    write_cards_json(entries)
    sheets = render_sheets(entries)
    total_bytes = sum(p.stat().st_size for p in SP_DIR.glob("*.jpg"))
    print(f"cards: {len(entries)}")
    print(f"sheets: {sheets}")
    print(f"gallery/sp total: {total_bytes / (1024 * 1024):.2f} MB")


if __name__ == "__main__":
    main()
