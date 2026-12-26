from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from capacidade_housekeeping.analysis import DataError, Snapshot, analyze, load_snapshots
from capacidade_housekeeping.cli import main

ROOT = Path(__file__).resolve().parents[1]


class AnalysisTests(unittest.TestCase):
    def test_synthetic_dataset_loads_and_has_both_demo_systems(self):
        snapshots = load_snapshots(ROOT / "data" / "snapshots_sinteticos.csv")
        self.assertEqual(len(snapshots), 12)
        self.assertEqual({item.system for item in snapshots}, {"SAP-PRD-DEMO", "SAP-QAS-DEMO"})

    def test_disk_growth_gets_transparent_horizon_signal(self):
        results = analyze(load_snapshots(ROOT / "data" / "snapshots_sinteticos.csv"))
        production_demo = next(item for item in results if item.system == "SAP-PRD-DEMO")
        disk = next(item for item in production_demo.resources if item.name == "Disco utilizado")
        self.assertEqual(disk.status, "LIMIAR PROJETADO NO HORIZONTE")
        self.assertGreater(disk.monthly_change, 0)
        self.assertIsNotNone(disk.months_to_threshold)
        self.assertIn("Nenhum arquivo", production_demo.housekeeping_note)

    def test_single_observation_does_not_invent_a_trend(self):
        snapshot = Snapshot(date(2025, 1, 1), "ONE", 4, 50, 16, 50, 100, 40)
        result = analyze([snapshot])[0]
        for resource in result.resources:
            self.assertIsNone(resource.monthly_change)
            self.assertIsNone(resource.projected_used)
            self.assertIn("indisponível", resource.trend)

    def test_invalid_percentage_is_rejected(self):
        snapshot = Snapshot(date(2025, 1, 1), "ONE", 4, 50, 16, 50, 100, 40)
        with self.assertRaises(DataError):
            analyze([snapshot], disk_threshold_pct=0)

    def test_non_finite_horizon_is_rejected(self):
        snapshot = Snapshot(date(2025, 1, 1), "ONE", 4, 50, 16, 50, 100, 40)
        with self.assertRaises(DataError):
            analyze([snapshot], horizon_months=float("nan"))

    def test_duplicate_system_date_is_rejected(self):
        content = (
            "date,system,cpu_cores,cpu_p95_pct,memory_gb,memory_p95_pct,disk_gb,disk_used_gb\n"
            "2025-01-01,X,4,50,16,50,100,40\n"
            "2025-01-01,X,4,51,16,50,100,41\n"
        )
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", suffix=".csv") as file:
            file.write(content)
            file.flush()
            with self.assertRaisesRegex(DataError, "duplicado"):
                load_snapshots(file.name)

    def test_cli_can_return_json(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exit_code = main([str(ROOT / "data" / "snapshots_sinteticos.csv"), "--format", "json"])
        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(len(payload["systems"]), 2)


if __name__ == "__main__":
    unittest.main()
