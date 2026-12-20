# Pokémon Card Gallery

A photo gallery and searchable database for my Pokémon TCG collection, with a few helper scripts for checking what's already owned.

## What's inside

```
data/
  collection.db        SQLite database: every card, set, photo and Pokédex entry
  schema.sql           table and view definitions (rebuild an empty db from this)
gallery/
  index.html           the static web gallery
  cards.json           card data for the gallery (generated)
  photos/              binder and loose-card photos
  sp/                  sprite sheets (generated)
scripts/
  build_gallery.py     regenerates gallery/cards.json and gallery/sp/ from the database
  find_card.py         command-line lookup: do I already own this card?
  add_photo.py         adds a new photo and its cards in one step
LICENSE
```

## Viewing the gallery locally

The gallery loads its data with `fetch()`, so it needs a web server. Opening `index.html` directly from the file system won't load any cards.

```sh
cd gallery
python3 -m http.server 8000
```

Then open <http://localhost:8000> in your browser.

## Publishing with GitHub Pages (optional)

In the repository, go to **Settings → Pages**, choose **Deploy from a branch**, and pick your branch. Pages only lets you choose the root `/` or `/docs` folder, not `/gallery`. If you deploy from the root, the gallery will be at `https://<your-user>.github.io/<repo-name>/gallery/`.

## Searching the collection

`scripts/find_card.py` answers "do I already own this card?" It needs only Python 3 and opens the database read-only.

```sh
python3 scripts/find_card.py charizard                  # match on name, set or number
python3 scripts/find_card.py pikachu --set "Base Set"   # narrow by set
python3 scripts/find_card.py --number 58/102            # match on printed number
python3 scripts/find_card.py --dex 25                   # every card of National Pokédex #25
python3 scripts/find_card.py --missing --gen 3 --no-mega
python3 scripts/find_card.py --summary                  # collection statistics
```

Each search prints a table with the name, set, number, printing, language, quantity, estimated value and photo pocket, followed by a line such as `3 matches, 5 copies, est. $12.40`.

## Querying the database directly

The database is a standard SQLite file, so you can use the `sqlite3` command-line tool or any SQLite client.

```sql
-- Ten most valuable cards (value of one near-mint copy)
SELECT name, set_name, card_number, printing, est_value_usd
FROM cards ORDER BY est_value_usd DESC LIMIT 10;

-- Copies per set, biggest sets first
SELECT set_name, SUM(qty) AS copies
FROM cards GROUP BY set_name ORDER BY copies DESC LIMIT 10;

-- Generation 1 Pokédex entries you don't own yet
SELECT pokedex_no, name FROM missing_pokedex WHERE generation = 1;
```

```sh
sqlite3 data/collection.db "SELECT * FROM summary;"
```

## Adding new cards

`scripts/add_photo.py` does it in one step. It rotates the photo upright, shrinks it, strips all metadata, adds the photo and its cards to the database, blurs everything outside the cards and rebuilds the gallery.

1. List the cards in the photo in a CSV file. Only `pocket` and `name` are required; pockets are numbered 1–9, left to right, top to bottom:

   ```csv
   pocket,name,pokedex_no,qty,set_name,card_number,rarity,printing,language,est_value_usd,year_issued,notes,crop_x0,crop_y0,crop_x1,crop_y1
   1,Pikachu,25,1,Base Set,58/102,Common,Unlimited,English,1.50,1999,,,,,
   5,Mewtwo,150,1,Base Set,10/102,Holo Rare,Unlimited,English,25.00,1999,,,,,
   ```

2. Run the script with the photo straight from your phone:

   ```sh
   python3 scripts/add_photo.py ~/Downloads/IMG_9200.jpeg --cards new_cards.csv
   ```

With the crop columns left empty, each card is placed in its pocket of a 3×3 grid. Use `--grid 1x1` for a single loose card, or fill in `crop_x0`–`crop_y1` (fractions of the photo's width and height) for an exact crop. `--no-blur` keeps the background sharp.

If you edit the database by hand instead, run `python3 scripts/build_gallery.py` afterwards to refresh the gallery.

## Collection stats

Figures from the `summary` view, as of December 2026.

| Measure | Value |
| --- | --- |
| Total cards (copies) | 2,522 |
| Unique cards | 1,690 |
| Estimated value | $5,687.41 |
| Copies worth $20 or more | 32 |
| Pokédex entries missing (species and regional forms) | 419 |
| Pokédex entries missing (including Mega Evolutions) | 488 |

## About the prices

Values are estimates of a near-mint copy of each card. Most use the TCGplayer market price. Vintage and promo cards worth $5 or more use the median of recent sold eBay listings. Prices change, so treat them as a guide.

Topps cards are part of the collection and are kept in the database, but they don't count toward the Pokédex.
