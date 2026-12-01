"""Check stable ownership and load balance across skewed depot data."""
import json
import os
import subprocess
import sys
import unittest
from collections import Counter

from lab.common import ROOT
from lab.s2.distdata import parcels
from lab.s2.shard import shard_key, shard_of


class ShardTests(unittest.TestCase):
    def test_ownership_is_independent_of_python_hash_seed(self):
        code = (
            "import json; from lab.s2.shard import shard_key, shard_of; "
            "print(json.dumps([shard_of(shard_key(f'HCM-0042-{i:07d}'), 4) "
            "for i in range(40)]))"
        )
        owners = [json.loads(subprocess.check_output(
            [sys.executable, "-c", code], cwd=ROOT,
            env=os.environ | {"PYTHONHASHSEED": str(seed)}, text=True, timeout=10,
        )) for seed in (1, 2)]
        self.assertEqual(owners[0], owners[1])

    def test_skewed_depots_still_produce_balanced_shards(self):
        for seed in (7, 17, 101):
            ids = parcels(seed=seed)
            for n in (2, 4, 8):
                with self.subTest(seed=seed, workers=n):
                    counts = Counter(shard_of(shard_key(p), n) for p in ids)
                    self.assertEqual(set(counts), set(range(n)))
                    self.assertLessEqual(max(counts.values()) / (len(ids) / n), 1.25)


if __name__ == "__main__":
    unittest.main()
