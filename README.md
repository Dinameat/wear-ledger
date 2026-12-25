# WearLedger

**Created by Dina Torabi** — GitHub: [@Dinameat](https://github.com/Dinameat)

> **Attribution:** This project was designed and built by Dina Torabi. If you reuse or adapt the code, please keep this credit and link back to [@Dinameat/wear-ledger](https://github.com/Dinameat/wear-ledger). Released under the [GNU GPL v3.0 or later](LICENSE): modified versions must stay open source under the same license and keep the author's name.

A small, educational Python project that turns a **synthetic** wardrobe list and a wear log into simple wardrobe-usage insights: what you actually wear, what sits unused, and what it costs per wear.
> **Status:** v0.1.0 — working CLI, 28 tests passing. All data is made up for practice, not a real wardrobe. Standard library only, Python 3.9+.

## Why this project
Capsule Mixer showed how to pick outfits from a wardrobe. WearLedger closes the loop: it looks at what was actually worn over time and answers practical questions such as "which pieces never leave the closet?", "what does each wear cost me?", and "which category do I over-buy?".
It is a small portfolio project for practising CSV joins, date handling, aggregation, clear reports, tests, and honest documentation.

## What the program does
A command-line program reads the two CSVs and prints a short text report (or JSON with `--json`):
```text
$ python3 wear_ledger.py summary
Items: 14 | Wear events: 213 | Days covered: 111
Never worn: shoes_03 (brown suede derby shoes), top_03 (beige linen blouse)
Most worn: acc_01 tan leather tote — 26 wears (cost per wear 3.27 EUR)
Highest cost per wear: outer_01 camel wool coat — 11.81 EUR
```
Commands:
- `summary` — totals, date range, most/least worn pieces, highest cost per wear, never-worn list.
- `unused` — items with zero wears, most expensive first.
- `category` — items, wears, spend and cost per wear per category.
- `item ITEM_ID` — one item's details, wear history and cost per wear.

Flags: `--items PATH`, `--wears PATH` (defaults: `data/wardrobe_items.csv` and `data/wear_log.csv` next to the script), `--start-date YYYY-MM-DD`, `--end-date YYYY-MM-DD` (filter wear events only), `--json`.

Exit codes: `0` success, `1` CLI usage error, `2` data/CSV error (message on stderr).
A wear dated before the item's purchase date prints `WARNING:` on stderr but the event is kept.

## Synthetic dataset
`data/wardrobe_items.csv` (14 invented items)
| Column | Meaning | Example |
|---|---|---|
| `item_id` | Short unique ID | `top_01` |
| `name` | Item name | `navy merino sweater` |
| `category` | `top`, `bottom`, `outerwear`, `shoes`, `accessory` | `top` |
| `fabric` | Material | `merino wool` |
| `purchase_date` | ISO date | `2024-10-02` |
| `price_eur` | Price in EUR | `79.00` |

`data/wear_log.csv` (213 invented wear events, 2026-09-01 to 2026-12-20)
| Column | Meaning | Example |
|---|---|---|
| `wear_id` | Unique event ID | `w0001` |
| `item_id` | Must exist in `wardrobe_items.csv` | `top_01` |
| `wear_date` | ISO date | `2026-09-01` |
| `occasion` | `office`, `casual`, `smart-casual` | `office` |

All values are invented. Do not put real purchases, receipts, or personal wardrobe data in the repo.

## Validation and definitions
1. Cost per wear = `price_eur / wears`; zero wears shows `—` in text and `null` in JSON.
2. `item_id` / `wear_id` must be unique; an unknown `item_id` in the wear log is an error (row and line reported).
3. Dates must be real ISO `YYYY-MM-DD`; a wear before `purchase_date` is a warning, not an error.
4. `category` and `occasion` are strict enums: unknown values stop with exit code 2.
5. `price_eur` must be a finite number ≥ 0; `purchase_date` cannot be in the future.
6. CSVs may be UTF-8 with or without BOM (Excel export).
7. Category cost per wear = total spend of the category ÷ total wears of that category (includes zero-wear items in spend).
8. `--start-date` / `--end-date` filter wear events only, not purchase dates; an inverted range gives a warning and zero events.

## Suggested project structure
```text
wear-ledger/
├── README.md
├── pyproject.toml
├── .github/workflows/tests.yml
├── data/
│   ├── wardrobe_items.csv
│   ├── wear_log.csv
│   └── data_dictionary.md
├── wear_ledger.py
└── tests/
    └── test_wear_ledger.py
```

## How to run and test
```bash
cd wear-ledger
python3 wear_ledger.py summary
python3 wear_ledger.py unused
python3 wear_ledger.py category
python3 wear_ledger.py item acc_01
python3 wear_ledger.py --start-date 2026-12-01 --end-date 2026-12-20 summary
python3 -m unittest discover -s tests -v
```
No installation is needed (standard library only). `pyproject.toml` and the GitHub Actions workflow run the tests on every push/PR.

## Limitations
- Cost per wear ignores resale value, repair/cleaning costs, and inflation.
- `--start-date` / `--end-date` filter wear events only, so an item with zero wears inside the window still appears in `unused` and lowers its category's numbers.
- Category cost per wear is aggregate spend ÷ aggregate wears, not the average of per-item values.
- Prices are parsed as floats for display; a financial app would use `decimal.Decimal`.
- Data is synthetic and small; this is not a shopping or wardrobe audit tool.

## قواعد و محدودیت‌ها
- فقط از دادهٔ ساختگی استفاده کن و آن را دادهٔ واقعی معرفی نکن.
- این یک ابزار آموزشی است، نه توصیهٔ خرید یا تحلیل واقعی کمد لباس.
- بدون هوش مصنوعی و بدون وابستگی خارجی؛ فقط کتابخانهٔ استاندارد پایتون.

## Author & License

Created by **Dina Torabi** ([@Dinameat](https://github.com/Dinameat)). Licensed under the [GNU General Public License v3.0 or later](LICENSE) (GPL-3.0-or-later). You may use, modify and share it, including commercially, but any copy or modified version must keep the copyright notice and credit to Dina Torabi, and anything you distribute based on it must stay under the same GPL license with its source code available. You may not claim you wrote it or remove the author's name.
