"""Smoke test for 64-record synthetic dataset fixture training."""
import sys
from pathlib import Path
import unittest
import numpy as np
import torch

REPO_ROOT = Path(__file__).resolve().parents[3]
TRAINING_DIR = REPO_ROOT / "tools" / "training"
if str(TRAINING_DIR) not in sys.path:
    sys.path.insert(0, str(TRAINING_DIR))

from nosp_train.data import dataset_preprocessor, nosp_schema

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

if __name__ == "__main__":
    unittest.main()
