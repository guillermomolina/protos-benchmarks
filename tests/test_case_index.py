# THE LICENSED WORK IS PROVIDED UNDER THE TERMS OF THE ADAPTIVE PUBLIC LICENSE
# ("LICENSE") AS FIRST COMPLETED BY: Guillermo Adrián Molina. ANY USE, PUBLIC
# DISPLAY, PUBLIC PERFORMANCE, REPRODUCTION OR DISTRIBUTION OF, OR PREPARATION OF
# DERIVATIVE WORKS BASED ON, THE LICENSED WORK CONSTITUTES RECIPIENT'S ACCEPTANCE
# OF THIS LICENSE AND ITS TERMS, WHETHER OR NOT SUCH RECIPIENT READS THE TERMS OF
# THE LICENSE. "LICENSED WORK" AND "RECIPIENT" ARE DEFINED IN THE LICENSE. A COPY
# OF THE LICENSE IS LOCATED IN THE TEXT FILE ENTITLED "LICENSE.TXT" ACCOMPANYING
# THE CONTENTS OF THIS FILE. IF A COPY OF THE LICENSE DOES NOT ACCOMPANY THIS
# FILE, A COPY OF THE LICENSE MAY ALSO BE OBTAINED AT THE FOLLOWING WEB SITE:
# https://github.com/guillermomolina/protos-benchmarks
#
# Software distributed under the License is distributed on an "AS IS" basis,
# WITHOUT WARRANTY OF ANY KIND, either express or implied. See the License for
# the specific language governing rights and limitations under the License.

"""Tests for the retained-results case index."""

import gzip
import json
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "harness"))

import case_index as ci


class CaseIndexTest(unittest.TestCase):

    def write(self, root, relative, value):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)

        if isinstance(value, bytes):
            path.write_bytes(value)
        else:
            path.write_text(json.dumps(value), encoding="utf-8")

        return Path(relative)

    def test_builds_case_entries_with_steady_statistics(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = "results/reference/camp/ruby--fib--reference-none/r1"
            sources = [
                self.write(root, run + "/summary.json", {
                    "measurement_valid": True,
                    "timing": {"steady_ns": [4, 2], "sample_calls": 2},
                }),
                self.write(root, run + "/metadata.json", {
                    "workload": "fib",
                    "language": "ruby",
                }),
                self.write(
                    root,
                    run + "/bgv/T-1[run].metrics.json.gz",
                    b"\x1f\x8b",
                ),
                self.write(root, run + "/raw/timing.log", b"x"),
                self.write(root, "results/reference/empty/README.md", b"x"),
            ]

            index = ci.build_index(root, sources, "rev")

        self.assertEqual("rev", index["migration_source_revision"])
        self.assertEqual({}, index["campaigns"]["reference/empty"])

        entries = index["campaigns"]["reference/camp"]["fib"]["ruby"]

        self.assertEqual(
            ["original_json", "original_json", "graph_metrics"],
            [entry["category"] for entry in entries],
        )
        self.assertTrue(entries[0]["source"].endswith("metadata.json"))
        self.assertNotIn("steady_statistics", entries[0])
        self.assertEqual(
            1.0,
            entries[1]["steady_statistics"]["min_ns_per_call"],
        )

    def test_orders_paths_by_component(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sources = []

            for name in ("x--smoke-none--correctness", "x--smoke-none"):
                sources.append(self.write(
                    root,
                    f"results/reference/camp/{name}/r/metadata.json",
                    {"workload": "w", "language": "js"},
                ))

            index = ci.build_index(root, sources, "rev")

        entries = index["campaigns"]["reference/camp"]["w"]["js"]

        self.assertIn("/x--smoke-none/", entries[0]["source"])

    def test_encoding_is_deterministic(self):
        index = {"campaigns": {"a/ç": {}}, "schema": 1}
        content = ci.encode(index)

        self.assertEqual(content, ci.encode(index))
        self.assertEqual(
            '{"campaigns":{"a/ç":{}},"schema":1}\n',
            gzip.decompress(content).decode("utf-8"),
        )


if __name__ == "__main__":
    unittest.main()
