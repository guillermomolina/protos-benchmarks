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

"""Tests for compact retained structural metrics."""

import gzip
import json
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "harness"))

import retained_results as rr


class RetainedResultsTest(unittest.TestCase):

    def make_graph(self, root, graphs):
        directory = root / "results/reference/campaign/case/bgv"
        directory.mkdir(parents=True)

        prefix = "TruffleHotSpotCompilation-123[run]"

        source = directory / (prefix + ".filter.json.gz")

        with gzip.open(source, "wt", encoding="utf-8") as stream:
            json.dump(graphs, stream)

        bgv = directory / (prefix + ".bgv.gz")

        with gzip.open(bgv, "wb") as stream:
            stream.write(b"synthetic fixture")

        return source

    def test_graph_metrics(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            source = self.make_graph(root, [
                {
                    "name": "After TruffleTier",
                    "graph_type": "defaultType",
                    "nodes": [{"class": "ASTNode"}],
                },
                {
                    "name": "After TruffleTier",
                    "graph_type": "StructuredGraph",
                    "nodes": [
                        {"class": "IfNode"},
                        {"class": "IfNode"},
                        {"class": "LoopBeginNode"},
                    ],
                },
            ])

            record = rr.graph_record(root, source)

            self.assertEqual(record["status"], "AVAILABLE")
            self.assertEqual(record["compilation_id"], 123)
            self.assertEqual(record["graphs_in_dump"], 2)

            metrics = record["selected_phase"]

            self.assertEqual(metrics["node_count"], 3)
            self.assertEqual(metrics["control_flow_splits"], 2)
            self.assertEqual(metrics["loops"], 1)
            self.assertEqual(metrics["node_class_histogram"], {
                "IfNode": 2,
                "LoopBeginNode": 1,
            })

    def test_ambiguous_phase_is_not_accepted(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            graph = {
                "name": "After TruffleTier",
                "graph_type": "StructuredGraph",
                "nodes": [{"class": "IfNode"}],
            }

            source = self.make_graph(root, [graph, graph])
            record = rr.graph_record(root, source)

            self.assertEqual(record["status"], "PHASE_AMBIGUOUS")
            self.assertIsNone(record["selected_phase"])
            self.assertEqual(len(record["phase_candidates"]), 2)

    def test_missing_phase_is_not_zero_nodes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            source = self.make_graph(root, [{
                "name": "Another phase",
                "graph_type": "StructuredGraph",
                "nodes": [{"class": "IfNode"}],
            }])

            record = rr.graph_record(root, source)

            self.assertEqual(record["status"], "PHASE_MISSING")
            self.assertIsNone(record["selected_phase"])

    def test_missing_bgv_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = self.make_graph(root, [])

            bgv = source.with_name(
                source.name.removesuffix(".filter.json.gz")
                + ".bgv.gz"
            )

            bgv.unlink()

            with self.assertRaises(ValueError):
                rr.graph_record(root, source)

    def test_summary_is_deterministic(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)

            campaigns = {
                "reference/campaign": {
                    "schema": 1,
                    "graph_evidence": [],
                    "bytecode_evidence": [],
                },
            }

            size = rr.publish(output, campaigns)

            self.assertGreater(size, 0)
            self.assertEqual(
                rr.publish(output, campaigns, check=True),
                size,
            )

            destination = (
                output / "reference/campaign/artifact-metrics.json"
            )

            destination.write_text("{}", encoding="utf-8")

            with self.assertRaises(ValueError):
                rr.publish(output, campaigns, check=True)

            with self.assertRaises(ValueError):
                rr.publish(output, campaigns)


    def test_consolidation_preserves_original_documents(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            graph = self.make_graph(root, [{
                "name": "After TruffleTier",
                "graph_type": "StructuredGraph",
                "nodes": [{"class": "IfNode"}],
            }])

            case = graph.parent.parent
            capture = case / "capture.json"

            original = {
                "workload": "bubble-sort",
                "language": "protos",
                "requested_tier": 1,
                "capture_valid": True,
                "harness": {"git_head": "historical-revision"},
            }

            capture.write_text(
                json.dumps(original), encoding="utf-8"
            )

            sources = [graph, capture]

            campaigns = rr.consolidated_campaigns(
                root,
                sources,
                rr.collect(root, sources),
                "migration-revision",
            )

            campaign = campaigns["reference/campaign"]

            records = campaign["cases"]["bubble-sort"]["protos"]

            self.assertEqual(len(records), 2)

            by_category = {
                record["category"]: record for record in records
            }

            self.assertEqual(
                by_category["original_json"]["record"]["document"],
                original,
            )

            self.assertEqual(
                by_category["graph_metrics"]["identity_source"],
                capture.relative_to(root).as_posix(),
            )

            self.assertEqual(
                campaign["migration_source_revision"],
                "migration-revision",
            )

            counts = rr.consolidated_inventory(campaigns)

            self.assertEqual(counts["original_json"], 1)
            self.assertEqual(counts["graph_metrics"], 1)
            self.assertEqual(counts["unassigned_graph_metrics"], 0)

            output = root / "output"

            size = rr.publish(output, campaigns, compact=True)

            self.assertEqual(
                rr.publish(
                    output, campaigns,
                    check=True, compact=True
                ),
                size,
            )

            with gzip.open(
                output / "reference/campaign/results.json.gz",
                "rt",
                encoding="utf-8",
            ) as stream:
                self.assertEqual(json.load(stream), campaign)

    def test_unassigned_graph_is_retained_without_guessing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            graph = self.make_graph(root, [{
                "name": "After TruffleTier",
                "graph_type": "StructuredGraph",
                "nodes": [{"class": "IfNode"}],
            }])

            campaigns = rr.consolidated_campaigns(
                root,
                [graph],
                rr.collect(root, [graph]),
                "revision",
            )

            counts = rr.consolidated_inventory(campaigns)

            self.assertEqual(counts["graph_metrics"], 1)
            self.assertEqual(counts["unassigned_graph_metrics"], 1)
            self.assertEqual(counts["case_language_groups"], 0)

    def test_steady_statistics_preserve_sample_units(self):
        document = {
            "measurement_valid": True,
            "timing": {
                "sample_calls": 2,
                "steady_ns": [20, 40, 60],
            },
        }

        stats = rr.steady_statistics(document)

        self.assertEqual(stats["sample_count"], 3)
        self.assertEqual(stats["min_ns_per_call"], 10)
        self.assertEqual(stats["max_ns_per_call"], 30)
        self.assertEqual(stats["mean_ns_per_call"], 20)
        self.assertEqual(stats["median_ns_per_call"], 20)

        document["measurement_valid"] = False

        self.assertIsNone(rr.steady_statistics(document))
