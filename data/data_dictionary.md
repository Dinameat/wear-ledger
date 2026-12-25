# Data dictionary — WearLedger (synthetic)

## wardrobe_items.csv
| Column | Type | Rules |
|---|---|---|
| `item_id` | string | unique, required, e.g. `top_01` |
| `name` | string | required, free text |
| `category` | enum | `top`, `bottom`, `outerwear`, `shoes`, `accessory` |
| `fabric` | string | required |
| `purchase_date` | date | `YYYY-MM-DD`, not in the future |
| `price_eur` | decimal | ≥ 0, two decimals |

## wear_log.csv
| Column | Type | Rules |
|---|---|---|
| `wear_id` | string | unique, required |
| `item_id` | string | must exist in `wardrobe_items.csv` |
| `wear_date` | date | `YYYY-MM-DD`; earlier than the item's `purchase_date` is a warning |
| `occasion` | enum | `office`, `casual`, `smart-casual` |

## Definitions
- **Wear count:** number of rows in `wear_log.csv` for an item.
- **Cost per wear:** `price_eur / wear_count`; undefined (`—` in text, `null` in JSON) when wear count is 0. Parsed as float for display; a financial app would use `decimal.Decimal`.
- **Never worn:** items in `wardrobe_items.csv` with no matching rows in the wear log.
- **Days covered:** `max(wear_date) − min(wear_date) + 1`.
- **Category cost per wear:** total `price_eur` of all items in the category ÷ total wears of that category (zero-wear items count in spend).
- **Purchase date semantics:** `purchase_date` is the earliest expected wear date; earlier wear events print a warning on stderr and are kept. A future `purchase_date` is rejected.
- **Strict enums:** `category` and `occasion` values outside the lists above are rejected with exit code 2 (not silently accepted).
- **Date filters:** `--start-date` / `--end-date` filter wear events only, not items or purchase dates.
- **Encoding:** UTF-8 with or without BOM is accepted.

## Validation errors (exit code 2)
- Missing file or missing column.
- Empty `item_id`, `name`, `fabric`, `wear_id`.
- Future `purchase_date`.
- Duplicate `item_id` or `wear_id`.
- Unknown `item_id` in the wear log (report `wear_id` and row number).
- Invalid date or invalid category/occasion value.
- Negative price.

## Sample checks
- Every `item_id` in the wear log exists in the items file.
- Sum of wears across all items equals the number of rows in the wear log.
