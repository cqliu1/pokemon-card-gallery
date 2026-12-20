-- Pokémon card collection database (SQLite).
-- Rebuild an empty database with:  sqlite3 data/collection.db < data/schema.sql

PRAGMA foreign_keys = ON;

-- Every set a card comes from, with the year it was issued.
CREATE TABLE sets (
    name        TEXT PRIMARY KEY,
    year_issued INTEGER
);

-- Binder / loose-card photos. file is relative to the repository root.
CREATE TABLE photos (
    id   TEXT PRIMARY KEY,          -- e.g. IMG_8830
    file TEXT NOT NULL UNIQUE       -- e.g. gallery/photos/8830.jpg
);

-- One row per card entry (a card in a photo pocket). qty counts identical copies.
CREATE TABLE cards (
    id            TEXT PRIMARY KEY,           -- <photo number>-<pocket>[suffix], e.g. 8830-1
    name          TEXT NOT NULL,
    pokedex_no    INTEGER,                    -- NULL for Trainer / Energy cards
    generation    INTEGER,
    qty           INTEGER NOT NULL DEFAULT 1 CHECK (qty >= 0),
    set_name      TEXT REFERENCES sets(name),
    card_number   TEXT,                       -- as printed, e.g. 44/102
    rarity        TEXT,
    printing      TEXT,                       -- Unlimited, Holo, Reverse Holo, 1st Edition…
    language      TEXT NOT NULL DEFAULT 'English',
    est_value_usd REAL,                       -- near-mint value of one copy
    status        TEXT,                       -- Matched / Needs confirmation
    price_url     TEXT,
    value_source  TEXT,
    notes         TEXT,
    photo_id      TEXT REFERENCES photos(id),
    pocket        INTEGER,                    -- 1–9 left to right, top to bottom
    crop_x0       REAL, crop_y0 REAL,         -- where the card sits in the photo,
    crop_x1       REAL, crop_y1 REAL,         -- as fractions (0–1) of width / height
    crop_adjusted INTEGER NOT NULL DEFAULT 0, -- 1 = crop was fixed by hand in the gallery
    aspect        REAL                        -- photo-cell aspect ratio used by the gallery
);

CREATE INDEX cards_name    ON cards(name);
CREATE INDEX cards_pokedex ON cards(pokedex_no);
CREATE INDEX cards_set     ON cards(set_name);

-- National Pokédex plus regional forms and Mega Evolutions, used for the "missing" list.
CREATE TABLE pokedex (
    entry      INTEGER PRIMARY KEY,
    pokedex_no INTEGER NOT NULL,
    name       TEXT NOT NULL UNIQUE,
    generation INTEGER,
    kind       TEXT NOT NULL CHECK (kind IN ('species', 'regional', 'mega'))
);

-- Topps cards are kept in the collection but don't count toward the Pokédex.
CREATE VIEW tcg_cards AS
SELECT * FROM cards WHERE set_name IS NULL OR set_name NOT LIKE 'Topps%';

-- Which Pokédex entries you own at least one Pokémon TCG card of.
-- A species counts only through cards that aren't one of its listed forms
-- (an "Alolan Vulpix" card doesn't tick Vulpix); a form counts by name.
CREATE VIEW pokedex_status AS
SELECT p.*,
       CASE p.kind
         WHEN 'species' THEN EXISTS (
             SELECT 1 FROM tcg_cards c
             WHERE c.pokedex_no = p.pokedex_no
               AND NOT EXISTS (SELECT 1 FROM pokedex f
                               WHERE f.kind <> 'species' AND f.pokedex_no = c.pokedex_no
                                 AND (c.name LIKE f.name || '%')))
         ELSE EXISTS (SELECT 1 FROM tcg_cards c WHERE c.name LIKE p.name || '%')
       END AS owned
FROM pokedex p;

CREATE VIEW missing_pokedex AS
SELECT pokedex_no, name, generation, kind FROM pokedex_status WHERE NOT owned
ORDER BY entry;

CREATE VIEW summary AS
SELECT
  (SELECT SUM(qty) FROM cards)                                            AS total_cards,
  (SELECT COUNT(*) FROM (SELECT DISTINCT name, set_name, card_number, printing, language FROM cards)) AS unique_cards,
  (SELECT ROUND(SUM(qty * COALESCE(est_value_usd, 0)), 2) FROM cards)     AS est_total_value_usd,
  (SELECT SUM(qty) FROM cards WHERE est_value_usd >= 20)                  AS cards_worth_20_plus,
  (SELECT COUNT(*) FROM cards WHERE status LIKE 'Needs%confirmation')     AS needs_confirmation,
  (SELECT COUNT(*) FROM missing_pokedex WHERE kind <> 'mega')             AS pokedex_missing_species_and_regional,
  (SELECT COUNT(*) FROM missing_pokedex)                                  AS pokedex_missing_incl_mega;
