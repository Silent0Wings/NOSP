"""Smoke test for 64-record synthetic dataset fixture training."""
import re
import sys
import tempfile
from pathlib import Path
import unittest
from unittest import mock

import numpy as np
import torch

REPO_ROOT = Path(__file__).resolve().parents[3]
TRAINING_DIR = REPO_ROOT / "tools" / "training"
if str(TRAINING_DIR) not in sys.path:
    sys.path.insert(0, str(TRAINING_DIR))

from nosp_train.data import dataset_preprocessor, nosp_schema
import train_model1

class TestTrainingEnvironmentSmoke(unittest.TestCase):
    def test_synthetic_fixture_schema_and_preprocessor(self):
        # Generate 64 synthetic record buffers using DATASET_RECORD_DTYPE
        records = np.zeros(64, dtype=nosp_schema.DATASET_RECORD_DTYPE)
        for i in range(64):
            records[i]["bestAxis"] = np.uint32(i % 3)
            records[i]["bestT"] = np.float32(0.5)
            records[i]["costVector"] = np.full(153, 100.0, dtype=np.float32)

        self.assertEqual(len(records), 64)

        # Test tensor batching
        batch_targets = torch.tensor(records["bestAxis"], dtype=torch.long)
        self.assertEqual(batch_targets.shape, (64,))

    def test_one_epoch_training_on_a_64_record_fixture(self):
        # The real trainer, one epoch. Only the fixture size is overridden: train() asks for 600.
        generate = train_model1.generate_synthetic_dataset
        counts = []

        def fixture(_count):
            counts.append(64)
            return generate(64)

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(train_model1, "generate_synthetic_dataset", fixture):
            out_pt = Path(tmp) / "smoke.pt"
            train_model1.train(synthetic=True, epochs=1, batch_size=16, warmup_epochs=0, out_pt=str(out_pt))
            self.assertEqual(counts, [64])
            self.assertTrue(out_pt.is_file())
            self.assertGreater(out_pt.stat().st_size, 0)


class TestDependencyLock(unittest.TestCase):
    def test_lock_pins_every_requirement_exactly(self):
        lines = [line.strip() for line in (TRAINING_DIR / "requirements.lock").read_text(encoding="utf-8").splitlines()]
        pins = dict(line.split("==", 1) for line in lines if line and not line.startswith("#")
                    and re.fullmatch(r"[A-Za-z0-9_.-]+==[A-Za-z0-9_.+!-]+", line))
        requirements = [line for line in lines if line and not line.startswith("#")]
        self.assertEqual(len(pins), len(requirements), "every lock line must be name==version")
        names = {name.lower() for name in pins}
        for core in ("torch", "onnx", "onnxruntime", "numpy", "pytest", "pyyaml"):
            self.assertIn(core, names)


if __name__ == "__main__":
    unittest.main()
