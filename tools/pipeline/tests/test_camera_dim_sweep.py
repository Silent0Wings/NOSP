"""camera_dim_sweep.py: the approval gate, the configuration counts of the plan and the
roll-provenance refusal. Pure planner tests: no datagen is ever run."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import camera_dim_sweep as cds  # noqa: E402


class CameraDimSweepTest(unittest.TestCase):
    def test_exits_3_and_writes_nothing_without_approved(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "sweeps"
            rc = cds.main(["--out-dir", str(out)])
            self.assertEqual(rc, cds.EXIT_NOT_APPROVED)
            self.assertFalse(out.exists())

    def test_audit_command_includes_reference_first(self):
        out = Path("sweeps")
        for dim, ref in (("fov", "fov_45_p1"), ("target", "target_ref"), ("roll", "roll_a1_0")):
            configs = cds.configs_for(dim)
            cmd = cds.audit_command("audit", out, dim, configs)
            self.assertNotIn("--dataset", cmd)
            files = cmd[cmd.index("--datasets") + 1].split(",")
            self.assertEqual(len(files), len(configs))
            self.assertEqual(Path(files[0]).name, f"{ref}.nospds")

    def test_plan_configuration_counts(self):
        self.assertEqual(len(cds.configs_for("fov")), 12)
        self.assertEqual(len(cds.configs_for("target")), 25)
        self.assertEqual(len(cds.configs_for("roll")), 11)

    def test_roll_gate_rows_first_and_flags_valid(self):
        first = [c.name for c in cds.configs_for("roll")[:3]]
        self.assertEqual(first, ["roll_a1_0", "roll_a1_90", "roll_a1_180"])
        flag_names = {"--fovy", "--fit-mode", "--target-offset", "--target-bearing-deg", "--roll-deg", "--aspect"}
        for dim in cds.DIMENSIONS:
            for c in cds.configs_for(dim):
                for tok in c.flags:
                    if tok.startswith("--"):
                        self.assertIn(tok, flag_names)

    def test_approved_writes_commands_only(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "sweeps"
            rc = cds.main(["--dim", "roll", "--approved", "--out-dir", str(out)])
            self.assertEqual(rc, cds.EXIT_OK)
            text = (out / "ROLL_sweep_commands.txt").read_text(encoding="utf-8")
            self.assertEqual(text.count("--roll-deg"), 11 - 3 + 3)  # every roll row, once
            self.assertEqual(list(out.glob("*.nospds")), [])  # nothing was run

    def test_check_provenance_refuses_direction_quaternion_with_roll(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "roll_a1_45.nospds.provenance.json").write_text(
                json.dumps({"orbit_roll_deg": 45.0, "pose_quat_convention": "direction_yaw_pitch"}))
            self.assertEqual(cds.check_provenance(d), cds.EXIT_ALIASING)
            (d / "roll_a1_45.nospds.provenance.json").write_text(
                json.dumps({"orbit_roll_deg": 45.0, "pose_quat_convention": "basis"}))
            self.assertEqual(cds.check_provenance(d), cds.EXIT_OK)


if __name__ == "__main__":
    unittest.main()
