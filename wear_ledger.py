#!/usr/bin/env python3
"""WearLedger: educational CLI for synthetic wardrobe usage and cost-per-wear.
Author: Dina Torabi (https://github.com/Dinameat)
Copyright (c) 2026 Dina Torabi. Licensed under GPL-3.0-or-later (see LICENSE).
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, NoReturn

EXIT_OK = 0
EXIT_USAGE = 1
EXIT_DATA_ERROR = 2

ALLOWED_CATEGORIES = frozenset({"top", "bottom", "outerwear", "shoes", "accessory"})
ALLOWED_OCCASIONS = frozenset({"office", "casual", "smart-casual"})
ZERO_WEAR_SYMBOL = "—"

ITEM_COLUMNS = (
    "item_id",
    "name",
    "category",
    "fabric",
    "purchase_date",
    "price_eur",
)
WEAR_COLUMNS = ("wear_id", "item_id", "wear_date", "occasion")


class LedgerDataError(Exception):
    """Raised when input CSVs violate schema, uniqueness, or referential rules."""


class LedgerArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that uses the documented usage exit code (1, not argparse's 2)."""

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, f"{self.prog}: error: {message}\n")


@dataclass(frozen=True)
class WardrobeItem:
    item_id: str
    name: str
    category: str
    fabric: str
    purchase_date: date
    price_eur: float


@dataclass(frozen=True)
class WearEvent:
    wear_id: str
    item_id: str
    wear_date: date
    occasion: str


@dataclass(frozen=True)
class LedgerDataset:
    items: dict[str, WardrobeItem]
    wears: list[WearEvent]
    warnings: list[str]


def parse_iso_date(raw: str, *, context: str) -> date:
    value = raw.strip()
    if len(value) != 10:
        raise LedgerDataError(f"{context}: invalid ISO date {raw!r} (expected YYYY-MM-DD)")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise LedgerDataError(
            f"{context}: invalid ISO date {raw!r} (expected YYYY-MM-DD)"
        ) from exc
    return parsed


def _parse_price(raw: str, *, context: str) -> float:
    value = raw.strip()
    try:
        price = float(value)
    except ValueError as exc:
        raise LedgerDataError(f"{context}: invalid price_eur {raw!r}") from exc
    if not math.isfinite(price):
        raise LedgerDataError(f"{context}: invalid price_eur {raw!r}")
    if price < 0:
        raise LedgerDataError(f"{context}: negative price_eur {price}")
    return price


def _validate_columns(
    fieldnames: list[str] | None, expected: tuple[str, ...], path: Path
) -> None:
    if not fieldnames:
        raise LedgerDataError(f"{path}: missing CSV header")
    missing = [col for col in expected if col not in fieldnames]
    if missing:
        raise LedgerDataError(f"{path}: missing required columns: {', '.join(missing)}")


def _open_csv(path: Path, label: str):
    if not path.exists():
        raise LedgerDataError(f"Missing {label} file: {path}")
    try:
        return path.open("r", encoding="utf-8-sig", newline="")
    except OSError as exc:
        raise LedgerDataError(f"{path}: cannot open file ({exc})") from exc


def load_items(path: Path) -> dict[str, WardrobeItem]:
    items: dict[str, WardrobeItem] = {}
    today = date.today()
    try:
        with _open_csv(path, "items") as handle:
            reader = csv.DictReader(handle)
            _validate_columns(reader.fieldnames, ITEM_COLUMNS, path)

            for row_num, row in enumerate(reader, start=2):
                context = f"{path}:{row_num}"
                item_id = (row.get("item_id") or "").strip()
                if not item_id:
                    raise LedgerDataError(f"{context}: empty item_id")
                if item_id in items:
                    raise LedgerDataError(f"{context}: duplicate item_id {item_id!r}")

                name = (row.get("name") or "").strip()
                if not name:
                    raise LedgerDataError(f"{context}: empty name for {item_id}")
                category = (row.get("category") or "").strip()
                if category not in ALLOWED_CATEGORIES:
                    allowed = ", ".join(sorted(ALLOWED_CATEGORIES))
                    raise LedgerDataError(
                        f"{context}: invalid category {category!r} for {item_id} "
                        f"(choose from: {allowed})"
                    )
                fabric = (row.get("fabric") or "").strip()
                if not fabric:
                    raise LedgerDataError(f"{context}: empty fabric for {item_id}")
                purchase_date = parse_iso_date(
                    row.get("purchase_date") or "", context=context
                )
                if purchase_date > today:
                    raise LedgerDataError(
                        f"{context}: purchase_date {purchase_date.isoformat()} for {item_id} "
                        "is in the future"
                    )
                price_eur = _parse_price(row.get("price_eur") or "", context=context)

                items[item_id] = WardrobeItem(
                    item_id=item_id,
                    name=name,
                    category=category,
                    fabric=fabric,
                    purchase_date=purchase_date,
                    price_eur=price_eur,
                )
    except UnicodeDecodeError as exc:
        raise LedgerDataError(f"{path}: file is not valid UTF-8 ({exc})") from exc
    except csv.Error as exc:
        raise LedgerDataError(f"{path}: CSV error ({exc})") from exc
    return items


def load_wears(
    path: Path, items: dict[str, WardrobeItem]
) -> tuple[list[WearEvent], list[str]]:
    wears: list[WearEvent] = []
    seen_wear_ids: set[str] = set()
    warnings: list[str] = []

    try:
        with _open_csv(path, "wear log") as handle:
            reader = csv.DictReader(handle)
            _validate_columns(reader.fieldnames, WEAR_COLUMNS, path)

            for row_num, row in enumerate(reader, start=2):
                context = f"{path}:{row_num}"
                wear_id = (row.get("wear_id") or "").strip()
                if not wear_id:
                    raise LedgerDataError(f"{context}: empty wear_id")
                if wear_id in seen_wear_ids:
                    raise LedgerDataError(f"{context}: duplicate wear_id {wear_id!r}")
                seen_wear_ids.add(wear_id)

                item_id = (row.get("item_id") or "").strip()
                if item_id not in items:
                    raise LedgerDataError(f"{context}: unknown item_id {item_id!r}")

                wear_date = parse_iso_date(row.get("wear_date") or "", context=context)
                occasion = (row.get("occasion") or "").strip()
                if occasion not in ALLOWED_OCCASIONS:
                    allowed = ", ".join(sorted(ALLOWED_OCCASIONS))
                    raise LedgerDataError(
                        f"{context}: invalid occasion {occasion!r} in wear {wear_id} "
                        f"(choose from: {allowed})"
                    )

                item = items[item_id]
                if wear_date < item.purchase_date:
                    warnings.append(
                        f"{context}: wear {wear_id} on {wear_date.isoformat()} is before "
                        f"purchase_date {item.purchase_date.isoformat()} for {item_id}"
                    )

                wears.append(
                    WearEvent(
                        wear_id=wear_id,
                        item_id=item_id,
                        wear_date=wear_date,
                        occasion=occasion,
                    )
                )
    except UnicodeDecodeError as exc:
        raise LedgerDataError(f"{path}: file is not valid UTF-8 ({exc})") from exc
    except csv.Error as exc:
        raise LedgerDataError(f"{path}: CSV error ({exc})") from exc
    return wears, warnings


def load_dataset(
    items_path: Path,
    wears_path: Path,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
) -> LedgerDataset:
    items = load_items(items_path)
    wears, warnings = load_wears(wears_path, items)

    if start_date is not None and end_date is not None and start_date > end_date:
        warnings.append(
            f"date filter start {start_date.isoformat()} is after end {end_date.isoformat()}; "
            "no wear events can match"
        )

    if start_date is not None or end_date is not None:
        filtered: list[WearEvent] = []
        for event in wears:
            if start_date is not None and event.wear_date < start_date:
                continue
            if end_date is not None and event.wear_date > end_date:
                continue
            filtered.append(event)
        wears = filtered

    return LedgerDataset(items=items, wears=wears, warnings=warnings)


def cost_per_wear(price_eur: float, wear_count: int) -> float | None:
    if wear_count <= 0:
        return None
    return price_eur / wear_count


def _format_cpw(cpw: float | None) -> str:
    return ZERO_WEAR_SYMBOL if cpw is None else f"{cpw:.2f} EUR"


def _rounded(cpw: float | None) -> float | None:
    return None if cpw is None else round(cpw, 2)


def build_summary(dataset: LedgerDataset) -> dict[str, Any]:
    counts = Counter(event.item_id for event in dataset.wears)
    wear_dates = [event.wear_date for event in dataset.wears]

    if wear_dates:
        min_date = min(wear_dates)
        max_date = max(wear_dates)
        days_covered = (max_date - min_date).days + 1
        date_range: dict[str, Any] = {
            "start": min_date.isoformat(),
            "end": max_date.isoformat(),
            "days_covered": days_covered,
        }
    else:
        date_range = {"start": None, "end": None, "days_covered": 0}

    unused_items = [
        item for item_id, item in dataset.items.items() if counts[item_id] == 0
    ]
    unused_sorted = sorted(unused_items, key=lambda it: (-it.price_eur, it.item_id))

    worn_items = [
        (item, counts[item_id])
        for item_id, item in dataset.items.items()
        if counts[item_id] > 0
    ]

    most_worn = None
    least_worn = None
    highest_cpw = None

    if worn_items:
        top_item, top_count = sorted(
            worn_items, key=lambda pair: (-pair[1], pair[0].price_eur, pair[0].item_id)
        )[0]
        most_worn = {
            "item_id": top_item.item_id,
            "name": top_item.name,
            "wears": top_count,
            "cost_per_wear_eur": _rounded(cost_per_wear(top_item.price_eur, top_count)),
        }

        low_item, low_count = sorted(
            worn_items, key=lambda pair: (pair[1], pair[0].item_id)
        )[0]
        least_worn = {
            "item_id": low_item.item_id,
            "name": low_item.name,
            "wears": low_count,
            "cost_per_wear_eur": _rounded(cost_per_wear(low_item.price_eur, low_count)),
        }

        cpw_item, cpw_count = sorted(
            worn_items,
            key=lambda pair: (-(pair[0].price_eur / pair[1]), pair[0].item_id),
        )[0]
        highest_cpw = {
            "item_id": cpw_item.item_id,
            "name": cpw_item.name,
            "wears": cpw_count,
            "cost_per_wear_eur": _rounded(cost_per_wear(cpw_item.price_eur, cpw_count)),
        }

    return {
        "items_count": len(dataset.items),
        "wear_events_count": len(dataset.wears),
        "date_range": date_range,
        "never_worn": [
            {
                "item_id": item.item_id,
                "name": item.name,
                "price_eur": item.price_eur,
                "cost_per_wear_eur": None,
            }
            for item in unused_sorted
        ],
        "most_worn": most_worn,
        "least_worn": least_worn,
        "highest_cost_per_wear": highest_cpw,
        "warnings": dataset.warnings,
    }


def build_unused(dataset: LedgerDataset) -> list[dict[str, Any]]:
    counts = Counter(event.item_id for event in dataset.wears)
    unused = [
        item for item_id, item in dataset.items.items() if counts[item_id] == 0
    ]
    unused.sort(key=lambda it: (-it.price_eur, it.item_id))
    return [
        {
            "item_id": item.item_id,
            "name": item.name,
            "category": item.category,
            "price_eur": item.price_eur,
            "wears": 0,
            "cost_per_wear_eur": None,
        }
        for item in unused
    ]


def build_category(dataset: LedgerDataset) -> list[dict[str, Any]]:
    counts = Counter(event.item_id for event in dataset.wears)
    by_cat_items: dict[str, list[WardrobeItem]] = defaultdict(list)
    for item in dataset.items.values():
        by_cat_items[item.category].append(item)

    rows: list[dict[str, Any]] = []
    for category in sorted(by_cat_items):
        cat_items = by_cat_items[category]
        spend = sum(it.price_eur for it in cat_items)
        wears = sum(counts[it.item_id] for it in cat_items)
        cpw = cost_per_wear(spend, wears)
        rows.append(
            {
                "category": category,
                "items": len(cat_items),
                "spend_eur": round(spend, 2),
                "wears": wears,
                "cost_per_wear_eur": _rounded(cpw),
            }
        )
    return rows


def build_item_report(dataset: LedgerDataset, item_id: str) -> dict[str, Any]:
    if item_id not in dataset.items:
        raise LedgerDataError(f"Unknown item_id: {item_id!r}")

    item = dataset.items[item_id]
    events = sorted(
        (ev for ev in dataset.wears if ev.item_id == item_id),
        key=lambda ev: (ev.wear_date, ev.wear_id),
    )
    wear_count = len(events)
    cpw = cost_per_wear(item.price_eur, wear_count)
    occasions = dict(sorted(Counter(ev.occasion for ev in events).items()))

    return {
        "item_id": item.item_id,
        "name": item.name,
        "category": item.category,
        "fabric": item.fabric,
        "purchase_date": item.purchase_date.isoformat(),
        "price_eur": item.price_eur,
        "wears": wear_count,
        "cost_per_wear_eur": _rounded(cpw),
        "occasions": occasions,
        "history": [
            {
                "wear_id": ev.wear_id,
                "wear_date": ev.wear_date.isoformat(),
                "occasion": ev.occasion,
            }
            for ev in events
        ],
    }


def _print_warnings(warnings: list[str]) -> None:
    for warning in warnings:
        print(f"WARNING: {warning}", file=sys.stderr)


def render_text(command: str, payload: Any) -> str:
    if command == "summary":
        dr = payload["date_range"]
        lines = [
            f"Items: {payload['items_count']} | Wear events: {payload['wear_events_count']} "
            f"| Days covered: {dr['days_covered']}"
        ]
        never = payload["never_worn"]
        if never:
            never_str = ", ".join(f"{it['item_id']} ({it['name']})" for it in never)
        else:
            never_str = "none"
        lines.append(f"Never worn: {never_str}")

        most = payload["most_worn"]
        if most:
            lines.append(
                f"Most worn: {most['item_id']} {most['name']} — {most['wears']} wears "
                f"(cost per wear {most['cost_per_wear_eur']:.2f} EUR)"
            )
        else:
            lines.append("Most worn: none")

        highest = payload["highest_cost_per_wear"]
        if highest:
            lines.append(
                f"Highest cost per wear: {highest['item_id']} {highest['name']} — "
                f"{highest['cost_per_wear_eur']:.2f} EUR"
            )
        else:
            lines.append("Highest cost per wear: none")
        return "\n".join(lines)

    if command == "unused":
        if not payload:
            return "No unused items."
        lines = [
            f"{it['item_id']} ({it['name']}) — {it['price_eur']:.2f} EUR | CPW: {ZERO_WEAR_SYMBOL}"
            for it in payload
        ]
        return "\n".join(lines)

    if command == "category":
        if not payload:
            return "No categories."
        lines = [
            f"{row['category']}: {row['items']} items | {row['wears']} wears | "
            f"spend {row['spend_eur']:.2f} EUR | CPW {_format_cpw(row['cost_per_wear_eur'])}"
            for row in payload
        ]
        return "\n".join(lines)

    if command == "item":
        cpw_str = _format_cpw(payload["cost_per_wear_eur"])
        lines = [
            f"{payload['item_id']} — {payload['name']} ({payload['category']}, {payload['fabric']})",
            f"Purchased: {payload['purchase_date']} | Price: {payload['price_eur']:.2f} EUR "
            f"| Wears: {payload['wears']} | CPW: {cpw_str}",
        ]
        if not payload["history"]:
            lines.append("History: none (no wear events).")
        else:
            lines.append("History:")
            for ev in payload["history"]:
                lines.append(f"  - {ev['wear_date']} [{ev['wear_id']}] ({ev['occasion']})")
        return "\n".join(lines)

    raise ValueError(f"Unknown command: {command}")


def build_parser() -> argparse.ArgumentParser:
    default_data_dir = Path(__file__).resolve().parent / "data"
    parser = LedgerArgumentParser(description="WearLedger CLI")
    parser.add_argument(
        "--items",
        type=Path,
        default=default_data_dir / "wardrobe_items.csv",
        help="Path to wardrobe_items.csv",
    )
    parser.add_argument(
        "--wears",
        type=Path,
        default=default_data_dir / "wear_log.csv",
        help="Path to wear_log.csv",
    )
    parser.add_argument("--start-date", type=str, default=None, help="Filter wears >= YYYY-MM-DD")
    parser.add_argument("--end-date", type=str, default=None, help="Filter wears <= YYYY-MM-DD")
    parser.add_argument("--json", action="store_true", help="Output machine-readable JSON")

    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("summary", help="Totals, date range, never-worn, and cost per wear")
    subparsers.add_parser("unused", help="Items with zero wears, sorted by price descending")
    subparsers.add_parser("category", help="Wears and spend per category")

    item_parser = subparsers.add_parser("item", help="One item's wear history and cost per wear")
    item_parser.add_argument("item_id", help="Target item_id")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        start_date = (
            parse_iso_date(args.start_date, context="--start-date")
            if args.start_date is not None
            else None
        )
        end_date = (
            parse_iso_date(args.end_date, context="--end-date")
            if args.end_date is not None
            else None
        )
        dataset = load_dataset(
            args.items,
            args.wears,
            start_date=start_date,
            end_date=end_date,
        )
        _print_warnings(dataset.warnings)

        if args.command == "summary":
            payload: Any = build_summary(dataset)
        elif args.command == "unused":
            payload = build_unused(dataset)
        elif args.command == "category":
            payload = build_category(dataset)
        elif args.command == "item":
            payload = build_item_report(dataset, args.item_id)
        else:
            return EXIT_USAGE
    except LedgerDataError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return EXIT_DATA_ERROR

    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(render_text(args.command, payload))
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
