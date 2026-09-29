"""Unit and integration tests for Validity Radius Heatmap reader and plotting."""

import sys
from pathlib import Path
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[3]
TRAINING_DIR = REPO_ROOT / "tools" / "training"
if str(TRAINING_DIR) not in sys.path:
    sys.path.insert(0, str(TRAINING_DIR))

import plot_validity_heatmap as pvh


class TestValidityHeatmapReaderAndPlots(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Look for smoke output or bunny test output
        candidates = [
            REPO_ROOT / "build" / "validity_heatmap_smoke",
            REPO_ROOT / "build" / "test_bunny",
        ]
        cls.data_dir = None
        for c in candidates:
            if (c / "map.nospvrm").exists() and (c / "anchors.csv").exists():
                cls.data_dir = c
                break

    def test_read_nospvrm_valid(self):
        if not self.data_dir:
            self.skipTest("No test heatmap data found in build/")

        map_path = self.data_dir / "map.nospvrm"
        parsed = pvh.read_nospvrm(map_path)

        self.assertEqual(parsed["magic"], "NOSPVRM\x00")
        self.assertIn(parsed["version"], (1, 2))
        self.assertGreater(parsed["count"], 0)
        self.assertEqual(len(parsed["entries"]), parsed["count"])
        if parsed["version"] >= 2:
            self.assertAlmostEqual(parsed["sampled_delta_r"], 0.4, places=2)

    def test_bad_crc_rejected(self):
        if not self.data_dir:
            self.skipTest("No test heatmap data found in build/")

        map_path = self.data_dir / "map.nospvrm"
        raw_bytes = bytearray(map_path.read_bytes())
        # Corrupt one byte in the header
        raw_bytes[10] ^= 0xFF

        with tempfile.TemporaryDirectory() as tmp_dir:
            corrupt_path = Path(tmp_dir) / "corrupt.nospvrm"
            corrupt_path.write_bytes(raw_bytes)
            with self.assertRaises(ValueError) as ctx:
                pvh.read_nospvrm(corrupt_path)
            self.assertIn("CRC32 mismatch", str(ctx.exception))

    def test_read_provenance_and_anchors(self):
        if not self.data_dir:
            self.skipTest("No test heatmap data found in build/")

        prov_path = self.data_dir / "provenance.json"
        if prov_path.exists():
            prov = pvh.read_provenance(prov_path)
            self.assertIn("command", prov)
            self.assertIn("mesh_hash", prov)
            self.assertIn("neighbors_per_anchor", prov)

        anchors_path = self.data_dir / "anchors.csv"
        anchors = pvh.read_anchors(anchors_path)
        self.assertGreater(len(anchors), 0)
        first = anchors[0]
        self.assertIn("valid_radius_R", first)
        self.assertIn("look_tolerance_deg", first)
        self.assertIn("noise_floor_rho", first)

    def test_generate_plots(self):
        if not self.data_dir:
            self.skipTest("No test heatmap data found in build/")

        with tempfile.TemporaryDirectory() as tmp_dir:
            out_dir = Path(tmp_dir)
            pvh.generate_all_plots(self.data_dir, out_dir)

            radius_png = out_dir / "heatmap_radius.png"
            look_png = out_dir / "heatmap_look.png"
            self.assertTrue(radius_png.exists())
            self.assertTrue(look_png.exists())
            self.assertGreater(radius_png.stat().st_size, 1000)
            self.assertGreater(look_png.stat().st_size, 1000)

    def test_heatmap_thread_invariance(self):
        import subprocess
        candidates = [
            REPO_ROOT / "build" / "bin" / "nosp_validity_heatmap.exe",
            REPO_ROOT / "build" / "bin" / "nosp_validity_heatmap",
            REPO_ROOT / "build" / "nosp_validity_heatmap.exe",
            REPO_ROOT / "build" / "nosp_validity_heatmap",
        ]
        exe = next((c for c in candidates if c.exists()), None)
        if not exe:
            self.skipTest("nosp_validity_heatmap executable not found")

        with tempfile.TemporaryDirectory() as tmp_dir:
            dir_t1 = Path(tmp_dir) / "t1"
            dir_t4 = Path(tmp_dir) / "t4"

            cmd_t1 = [str(exe), "--out", str(dir_t1), "--smoke", "--anchors", "4", "--rays", "16", "--threads", "1"]
            cmd_t4 = [str(exe), "--out", str(dir_t4), "--smoke", "--anchors", "4", "--rays", "16", "--threads", "4"]

            subprocess.run(cmd_t1, check=True, capture_output=True)
            subprocess.run(cmd_t4, check=True, capture_output=True)

            # Assert byte-identical outputs
            self.assertEqual(
                (dir_t1 / "anchors.csv").read_bytes(),
                (dir_t4 / "anchors.csv").read_bytes(),
                "anchors.csv mismatch between 1 and 4 threads"
            )
            self.assertEqual(
                (dir_t1 / "retention_samples.csv").read_bytes(),
                (dir_t4 / "retention_samples.csv").read_bytes(),
                "retention_samples.csv mismatch between 1 and 4 threads"
            )
            self.assertEqual(
                (dir_t1 / "map.nospvrm").read_bytes(),
                (dir_t4 / "map.nospvrm").read_bytes(),
                "map.nospvrm mismatch between 1 and 4 threads"
            )


if __name__ == "__main__":
    unittest.main()
