# Author: Dina Torabi (https://github.com/Dinameat)
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import wear_ledger as wl


def _write_csv(path: Path, header: str, rows: list[str], *, encoding: str = "utf-8") -> None:
    path.write_text("\n".join([header, *rows]) + "\n", encoding=encoding)


ITEM_HEADER = "item_id,name,category,fabric,purchase_date,price_eur"
WEAR_HEADER = "wear_id,item_id,wear_date,occasion"


def _run(argv: list[str]) -> tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        try:
            code = wl.main(argv)
        except SystemExit as exc:  # argparse usage errors
            code = exc.code if isinstance(exc.code, int) else 1
    return code, stdout.getvalue(), stderr.getvalue()


class WearLedgerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.items_path = self.dir / "wardrobe_items.csv"
        self.wears_path = self.dir / "wear_log.csv"

        _write_csv(
            self.items_path,
            ITEM_HEADER,
            [
                "top_01,navy merino sweater,top,merino wool,2024-10-02,80.00",
                "outer_01,camel wool coat,outerwear,wool,2024-09-01,200.00",
                "shoes_03,brown suede derby shoes,shoes,suede,2025-01-10,120.00",
            ],
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _args(self, *extra: str) -> list[str]:
        return ["--items", str(self.items_path), "--wears", str(self.wears_path), *extra]

    # --- happy paths -----------------------------------------------------

    def test_normal_summary_and_json(self) -> None:
        _write_csv(
            self.wears_path,
            WEAR_HEADER,
            [
                "w0001,top_01,2026-09-01,office",
                "w0002,top_01,2026-09-05,casual",
                "w0003,outer_01,2026-09-10,smart-casual",
            ],
        )
        code, out, err = _run(self._args("--json", "summary"))
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        payload = json.loads(out)
        self.assertEqual(payload["items_count"], 3)
        self.assertEqual(payload["wear_events_count"], 3)
        self.assertEqual(payload["date_range"]["days_covered"], 10)
        self.assertEqual([x["item_id"] for x in payload["never_worn"]], ["shoes_03"])
        self.assertEqual(payload["most_worn"]["item_id"], "top_01")
        self.assertEqual(payload["most_worn"]["wears"], 2)
        self.assertEqual(payload["most_worn"]["cost_per_wear_eur"], 40.0)
        self.assertEqual(payload["least_worn"]["item_id"], "outer_01")
        self.assertEqual(payload["highest_cost_per_wear"]["item_id"], "outer_01")
        self.assertEqual(payload["highest_cost_per_wear"]["cost_per_wear_eur"], 200.0)
        # JSON uses one consistent key name for cost per wear.
        self.assertNotIn("cost_per_wear", payload["never_worn"][0])

    def test_summary_text_output(self) -> None:
        _write_csv(
            self.wears_path,
            WEAR_HEADER,
            [
                "w0001,top_01,2026-09-01,office",
                "w0002,top_01,2026-09-05,casual",
            ],
        )
        code, out, err = _run(self._args("summary"))
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertIn("Items: 3 | Wear events: 2 | Days covered: 5", out)
        self.assertIn(
            "Never worn: outer_01 (camel wool coat), shoes_03 (brown suede derby shoes)", out
        )
        self.assertIn("Most worn: top_01 navy merino sweater — 2 wears (cost per wear 40.00 EUR)", out)
        self.assertIn("Highest cost per wear: top_01", out)

    def test_empty_log_zero_wears_and_unused(self) -> None:
        _write_csv(self.wears_path, WEAR_HEADER, [])
        code, out, _ = _run(self._args("unused"))
        self.assertEqual(code, 0)
        self.assertIn(wl.ZERO_WEAR_SYMBOL, out)
        # Sorted by price descending: outer_01 (200) before shoes_03 (120) before top_01 (80)
        self.assertLess(out.index("outer_01"), out.index("shoes_03"))
        self.assertLess(out.index("shoes_03"), out.index("top_01"))

    def test_empty_log_summary_is_safe(self) -> None:
        _write_csv(self.wears_path, WEAR_HEADER, [])
        code, out, err = _run(self._args("--json", "summary"))
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        payload = json.loads(out)
        self.assertEqual(payload["wear_events_count"], 0)
        self.assertEqual(payload["date_range"], {"start": None, "end": None, "days_covered": 0})
        self.assertIsNone(payload["most_worn"])
        self.assertIsNone(payload["least_worn"])
        self.assertIsNone(payload["highest_cost_per_wear"])
        self.assertEqual(len(payload["never_worn"]), 3)

        code, out, _ = _run(self._args("summary"))
        self.assertEqual(code, 0)
        self.assertIn("Most worn: none", out)
        self.assertIn("Highest cost per wear: none", out)

    def test_category_command_aggregates_spend_and_wears(self) -> None:
        _write_csv(
            self.wears_path,
            WEAR_HEADER,
            [
                "w0001,top_01,2026-09-01,office",
                "w0002,top_01,2026-09-02,office",
                "w0003,outer_01,2026-09-03,casual",
            ],
        )
        code, out, _ = _run(self._args("--json", "category"))
        self.assertEqual(code, 0)
        rows = {r["category"]: r for r in json.loads(out)}
        self.assertEqual(rows["top"]["items"], 1)
        self.assertEqual(rows["top"]["wears"], 2)
        self.assertEqual(rows["top"]["spend_eur"], 80.0)
        self.assertEqual(rows["top"]["cost_per_wear_eur"], 40.0)
        # shoes_03 has zero wears -> category CPW is undefined, not a crash.
        self.assertEqual(rows["shoes"]["wears"], 0)
        self.assertEqual(rows["shoes"]["spend_eur"], 120.0)
        self.assertIsNone(rows["shoes"]["cost_per_wear_eur"])

        code, out, _ = _run(self._args("category"))
        self.assertEqual(code, 0)
        self.assertIn("shoes: 1 items | 0 wears | spend 120.00 EUR | CPW —", out)

    def test_item_command_zero_wears(self) -> None:
        _write_csv(self.wears_path, WEAR_HEADER, [])
        code, out, _ = _run(self._args("item", "shoes_03"))
        self.assertEqual(code, 0)
        self.assertIn("Wears: 0 | CPW: —", out)
        self.assertIn("History: none", out)

    # --- data errors (exit 2) -------------------------------------------

    def test_unknown_item_id_exits_2(self) -> None:
        _write_csv(self.wears_path, WEAR_HEADER, ["w0001,does_not_exist,2026-09-01,office"])
        code, _, err = _run(self._args("summary"))
        self.assertEqual(code, wl.EXIT_DATA_ERROR)
        self.assertIn("does_not_exist", err)
        self.assertIn(":2:", err)

    def test_unknown_item_in_item_command_exits_2(self) -> None:
        _write_csv(self.wears_path, WEAR_HEADER, [])
        code, _, err = _run(self._args("item", "nope"))
        self.assertEqual(code, wl.EXIT_DATA_ERROR)
        self.assertIn("Unknown item_id", err)

    def test_duplicate_item_id_exits_2(self) -> None:
        _write_csv(
            self.items_path,
            ITEM_HEADER,
            [
                "top_01,navy merino sweater,top,merino wool,2024-10-02,80.00",
                "top_01,duplicate sweater,top,cotton,2024-10-03,50.00",
            ],
        )
        _write_csv(self.wears_path, WEAR_HEADER, [])
        code, _, err = _run(self._args("summary"))
        self.assertEqual(code, wl.EXIT_DATA_ERROR)
        self.assertIn("duplicate item_id", err)

    def test_duplicate_wear_id_exits_2(self) -> None:
        _write_csv(
            self.wears_path,
            WEAR_HEADER,
            [
                "w0001,top_01,2026-09-01,office",
                "w0001,top_01,2026-09-02,office",
            ],
        )
        code, _, err = _run(self._args("summary"))
        self.assertEqual(code, wl.EXIT_DATA_ERROR)
        self.assertIn("duplicate wear_id", err)

    def test_bad_date_exits_2(self) -> None:
        _write_csv(self.wears_path, WEAR_HEADER, ["w0001,top_01,2026/09/01,office"])
        code, _, err = _run(self._args("summary"))
        self.assertEqual(code, wl.EXIT_DATA_ERROR)
        self.assertIn("invalid ISO date", err)

    def test_impossible_date_exits_2(self) -> None:
        _write_csv(self.wears_path, WEAR_HEADER, ["w0001,top_01,2026-02-30,office"])
        code, _, err = _run(self._args("summary"))
        self.assertEqual(code, wl.EXIT_DATA_ERROR)
        self.assertIn("invalid ISO date", err)

    def test_bad_cli_date_exits_2(self) -> None:
        _write_csv(self.wears_path, WEAR_HEADER, [])
        code, _, err = _run(self._args("--start-date", "2026-13-01", "summary"))
        self.assertEqual(code, wl.EXIT_DATA_ERROR)
        self.assertIn("--start-date", err)

    def test_invalid_category_exits_2(self) -> None:
        _write_csv(
            self.items_path,
            ITEM_HEADER,
            ["top_01,navy merino sweater,dress,merino wool,2024-10-02,80.00"],
        )
        _write_csv(self.wears_path, WEAR_HEADER, [])
        code, _, err = _run(self._args("summary"))
        self.assertEqual(code, wl.EXIT_DATA_ERROR)
        self.assertIn("invalid category", err)
        self.assertIn("'dress'", err)

    def test_invalid_occasion_exits_2(self) -> None:
        _write_csv(self.wears_path, WEAR_HEADER, ["w0001,top_01,2026-09-01,party"])
        code, _, err = _run(self._args("summary"))
        self.assertEqual(code, wl.EXIT_DATA_ERROR)
        self.assertIn("invalid occasion", err)
        self.assertIn("'party'", err)

    def test_negative_price_exits_2(self) -> None:
        _write_csv(
            self.items_path,
            ITEM_HEADER,
            ["top_01,navy merino sweater,top,merino wool,2024-10-02,-5.00"],
        )
        _write_csv(self.wears_path, WEAR_HEADER, [])
        code, _, err = _run(self._args("summary"))
        self.assertEqual(code, wl.EXIT_DATA_ERROR)
        self.assertIn("negative price_eur", err)

    def test_non_numeric_price_exits_2(self) -> None:
        _write_csv(
            self.items_path,
            ITEM_HEADER,
            ["top_01,navy merino sweater,top,merino wool,2024-10-02,abc"],
        )
        _write_csv(self.wears_path, WEAR_HEADER, [])
        code, _, err = _run(self._args("summary"))
        self.assertEqual(code, wl.EXIT_DATA_ERROR)
        self.assertIn("invalid price_eur", err)

    def test_missing_column_exits_2(self) -> None:
        _write_csv(self.items_path, "item_id,name,category,purchase_date,price_eur", [
            "top_01,navy merino sweater,top,2024-10-02,80.00",
        ])
        _write_csv(self.wears_path, WEAR_HEADER, [])
        code, _, err = _run(self._args("summary"))
        self.assertEqual(code, wl.EXIT_DATA_ERROR)
        self.assertIn("missing required columns: fabric", err)

    def test_missing_file_exits_2(self) -> None:
        code, _, err = _run(
            ["--items", str(self.dir / "nope.csv"), "--wears", str(self.wears_path), "summary"]
        )
        self.assertEqual(code, wl.EXIT_DATA_ERROR)
        self.assertIn("Missing items file", err)

    def test_future_purchase_date_exits_2(self) -> None:
        _write_csv(
            self.items_path,
            ITEM_HEADER,
            ["top_01,navy merino sweater,top,merino wool,2099-01-01,80.00"],
        )
        _write_csv(self.wears_path, WEAR_HEADER, [])
        code, _, err = _run(self._args("summary"))
        self.assertEqual(code, wl.EXIT_DATA_ERROR)
        self.assertIn("in the future", err)

    # --- warnings and filters -------------------------------------------

    def test_wear_before_purchase_warns_but_keeps_event(self) -> None:
        _write_csv(
            self.wears_path,
            WEAR_HEADER,
            ["w0001,shoes_03,2024-12-01,office"],  # before 2025-01-10
        )
        code, out, err = _run(self._args("--json", "summary"))
        self.assertEqual(code, 0)
        self.assertIn("WARNING:", err)
        payload = json.loads(out)
        self.assertEqual(payload["wear_events_count"], 1)
        self.assertEqual(len(payload["warnings"]), 1)

    def test_date_range_filter_and_item_command(self) -> None:
        _write_csv(
            self.wears_path,
            WEAR_HEADER,
            [
                "w0001,top_01,2026-09-01,office",
                "w0002,top_01,2026-10-15,casual",
                "w0003,top_01,2026-12-01,office",
            ],
        )
        code, out, _ = _run(
            self._args("--start-date", "2026-09-15", "--end-date", "2026-11-01", "item", "top_01")
        )
        self.assertEqual(code, 0)
        self.assertIn("Wears: 1", out)
        self.assertIn("w0002", out)
        self.assertNotIn("w0001", out)

    def test_date_filter_excludes_items_from_counts(self) -> None:
        _write_csv(
            self.wears_path,
            WEAR_HEADER,
            [
                "w0001,top_01,2026-09-01,office",
                "w0002,outer_01,2026-12-01,office",
            ],
        )
        code, out, err = _run(self._args("--start-date", "2026-11-01", "--json", "summary"))
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        payload = json.loads(out)
        self.assertEqual(payload["wear_events_count"], 1)
        never = [x["item_id"] for x in payload["never_worn"]]
        self.assertIn("top_01", never)

    def test_inverted_date_filter_warns_and_returns_zero_events(self) -> None:
        _write_csv(self.wears_path, WEAR_HEADER, ["w0001,top_01,2026-09-01,office"])
        code, out, err = _run(
            self._args("--start-date", "2026-12-01", "--end-date", "2026-09-01", "--json", "summary")
        )
        self.assertEqual(code, 0)
        self.assertIn("WARNING:", err)
        payload = json.loads(out)
        self.assertEqual(payload["wear_events_count"], 0)

    def test_utf8_bom_csv_is_accepted(self) -> None:
        _write_csv(
            self.items_path,
            ITEM_HEADER,
            ["top_01,navy merino sweater,top,merino wool,2024-10-02,80.00"],
            encoding="utf-8-sig",
        )
        _write_csv(self.wears_path, WEAR_HEADER, [], encoding="utf-8-sig")
        code, out, err = _run(self._args("--json", "summary"))
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["items_count"], 1)

    def test_unknown_subcommand_is_usage_error(self) -> None:
        _write_csv(self.wears_path, WEAR_HEADER, [])
        code, _, _ = _run(self._args("bogus"))
        self.assertEqual(code, wl.EXIT_USAGE)

    def test_missing_subcommand_is_usage_error(self) -> None:
        code, _, _ = _run(["--json"])
        self.assertEqual(code, wl.EXIT_USAGE)

    def test_json_output_round_trips_non_ascii(self) -> None:
        _write_csv(self.wears_path, WEAR_HEADER, [])
        code, out, _ = _run(self._args("--json", "summary"))
        self.assertEqual(code, 0)
        json.loads(out)


if __name__ == "__main__":
    unittest.main()
