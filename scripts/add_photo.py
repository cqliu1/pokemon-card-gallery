#!/usr/bin/env python3
"""Add a new binder or loose-card photo, and its cards, to the collection.

    python3 scripts/add_photo.py ~/Downloads/IMG_9200.jpeg --cards new_cards.csv

What it does, in one step:
  1. Rotates the photo upright, shrinks it to 1600 px on the long edge and
     re-saves it with no metadata (no EXIF, GPS, device or timestamp data).
  2. Adds the photo and the cards listed in the CSV to data/collection.db
     (and any set that isn't in the database yet).
  3. Blurs everything outside the cards, so only the cards stay readable.
  4. Rebuilds the gallery (scripts/build_gallery.py).

The CSV has a header row. Only `pocket` and `name` are required:

    pocket,name,pokedex_no,qty,set_name,card_number,rarity,printing,language,est_value_usd,year_issued,notes,crop_x0,crop_y0,crop_x1,crop_y1
    1,Pikachu,25,1,Base Set,58/102,Common,Unlimited,English,1.50,1999,,,,,
    5,Mewtwo,150,1,Base Set,10/102,Holo Rare,Unlimited,English,25.00,1999,,0.36,0.35,0.64,0.65

Pockets are numbered 1-9, left to right, top to bottom. If the crop columns
are empty the card is placed in that pocket of an even grid (3x3 by default,
change it with --grid 1x1 for a single loose card, --grid 2x3, ...). Crop
values are fractions (0-1) of the photo's width and height.

Options:
  --id IMG_9200   photo id to use (default: taken from the file name)
  --no-blur       keep the background sharp
  --no-build      don't rebuild the gallery afterwards
"""
import argparse
import csv
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "collection.db"
PHOTOS = ROOT / "gallery" / "photos"
LONG_EDGE = 1600
PAD = 0.008  # keep a thin sharp margin around each card


def blur_outside(im, boxes):
    """Return a copy of im blurred and darkened everywhere except the boxes."""
    w, h = im.size
    bg = im.resize((max(1, w // 40), max(1, h // 40))).resize((w, h), Image.BILINEAR)
    bg = bg.filter(ImageFilter.GaussianBlur(25))
    bg = Image.eval(bg, lambda v: int(v * 0.6))
    for x0, y0, x1, y1 in boxes:
        box = (max(0, round((x0 - PAD) * w)), max(0, round((y0 - PAD) * h)),
               min(w, round((x1 + PAD) * w)), min(h, round((y1 + PAD) * h)))
        bg.paste(im.crop(box), box[:2])
    return bg


def grid_box(pocket, cols, rows):
    i = pocket - 1
    c, r = i % cols, i // cols
    if r >= rows:
        sys.exit(f"pocket {pocket} doesn't fit a {cols}x{rows} grid")
    return (c / cols, r / rows, (c + 1) / cols, (r + 1) / rows)


def num(value, kind=float):
    value = (value or "").strip()
    return kind(value) if value else None


def text(value):
    value = (value or "").strip()
    return value or None


def main():
    ap = argparse.ArgumentParser(description="Add a photo and its cards to the collection.")
    ap.add_argument("photo", type=Path, help="the photo from your phone")
    ap.add_argument("--cards", type=Path, help="CSV of the cards in the photo")
    ap.add_argument("--id", help="photo id, e.g. IMG_9200 (default: from the file name)")
    ap.add_argument("--grid", default="3x3", help="pocket grid as COLSxROWS (default 3x3)")
    ap.add_argument("--no-blur", action="store_true", help="don't blur the background")
    ap.add_argument("--no-build", action="store_true", help="don't rebuild the gallery")
    args = ap.parse_args()

    photo_id = args.id or (lambda m: m and f"IMG_{m.group(1)}")(re.search(r"(\d{4,})", args.photo.stem))
    if not photo_id or not re.fullmatch(r"IMG_\d+", photo_id):
        sys.exit("Couldn't work out a photo id from the file name; pass one with --id IMG_9200")
    number = photo_id[4:]
    out = PHOTOS / f"{number}.jpg"

    con = sqlite3.connect(DB)
    con.execute("PRAGMA foreign_keys = ON")
    if con.execute("SELECT 1 FROM photos WHERE id = ?", (photo_id,)).fetchone():
        sys.exit(f"{photo_id} is already in the database; pick another id with --id")

    cols, rows = (int(n) for n in args.grid.lower().split("x"))
    cards = []
    if args.cards:
        with open(args.cards, newline="", encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh):
                pocket = num(row.get("pocket"), int)
                name = text(row.get("name"))
                if not pocket or not name:
                    sys.exit(f"every card needs a pocket and a name: {row}")
                crop = [num(row.get(k)) for k in ("crop_x0", "crop_y0", "crop_x1", "crop_y1")]
                if None in crop:
                    crop = grid_box(pocket, cols, rows)
                cards.append((row, pocket, name, crop))

    # 1. upright, smaller, no metadata
    im = ImageOps.exif_transpose(Image.open(args.photo)).convert("RGB")
    scale = LONG_EDGE / max(im.size)
    if scale < 1:
        im = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)

    # 3. blur everything that isn't a card
    if cards and not args.no_blur:
        im = blur_outside(im, [c[3] for c in cards])
    elif not cards:
        print("No --cards given: the photo is added without blurring.")

    PHOTOS.mkdir(parents=True, exist_ok=True)
    im.save(out, "JPEG", quality=82, optimize=True, progressive=True)  # no exif= → stripped

    # 2. database rows
    aspect = round(im.width / im.height, 4)
    with con:
        con.execute("INSERT INTO photos (id, file) VALUES (?, ?)",
                    (photo_id, out.relative_to(ROOT).as_posix()))
        used = {r[0] for r in con.execute("SELECT id FROM cards WHERE photo_id = ?", (photo_id,))}
        for row, pocket, name, crop in cards:
            set_name = text(row.get("set_name"))
            if set_name:
                con.execute("INSERT OR IGNORE INTO sets (name, year_issued) VALUES (?, ?)",
                            (set_name, num(row.get("year_issued"), int)))
            card_id = f"{number}-{pocket}"
            suffix = ord("b")
            while card_id in used:
                card_id = f"{number}-{pocket}{chr(suffix)}"
                suffix += 1
            used.add(card_id)
            dex = num(row.get("pokedex_no"), int)
            gen = None
            if dex:
                gen = sum(dex >= start for start in (1, 152, 252, 387, 494, 650, 722, 810, 906))
            con.execute(
                """INSERT INTO cards (id, name, pokedex_no, generation, qty, set_name, card_number,
                       rarity, printing, language, est_value_usd, status, notes, photo_id, pocket,
                       crop_x0, crop_y0, crop_x1, crop_y1, aspect)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (card_id, name, dex, gen, num(row.get("qty"), int) or 1, set_name,
                 text(row.get("card_number")), text(row.get("rarity")), text(row.get("printing")),
                 text(row.get("language")) or "English", num(row.get("est_value_usd")),
                 "Matched" if set_name and text(row.get("card_number")) else "Needs confirmation",
                 text(row.get("notes")), photo_id, pocket, *[round(v, 4) for v in crop], aspect))
    con.execute("VACUUM")
    con.close()
    print(f"Added {photo_id} ({im.width}x{im.height}, {out.stat().st_size // 1024} KB) "
          f"with {len(cards)} card(s).")

    # 4. rebuild the gallery
    if not args.no_build:
        subprocess.run([sys.executable, str(ROOT / "scripts" / "build_gallery.py")], check=True)


if __name__ == "__main__":
    main()
