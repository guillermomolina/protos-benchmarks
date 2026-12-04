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

"""Compact structural metrics derived from benchmark artifacts."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import statistics
import subprocess
from pathlib import Path

import graph_evidence as ge


PHASE = "After TruffleTier"
SCHEMA_VERSION = 1


def sha256_file(path):
    digest = hashlib.sha256()

    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def json_bytes(value):
    return (
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ) + "\n"
    ).encode("utf-8")


def graph_record(root, source):
    bgv = source.with_name(
        source.name.removesuffix(".filter.json.gz") + ".bgv.gz"
    )

    if not bgv.is_file():
        raise ValueError(f"Missing BGV: {bgv}")

    with gzip.open(source, "rt", encoding="utf-8") as stream:
        document = json.load(stream)

    record = {
        "source": source.relative_to(root).as_posix(),
        "source_sha256": sha256_file(source),
        "bgv": bgv.relative_to(root).as_posix(),
        "bgv_compressed_sha256": sha256_file(bgv),
        "compilation_id": ge.dump_comp_id(
            bgv.name.removesuffix(".gz")
        ),
    }

    record.update(graph_document_metrics(document))

    return record


def graph_document_metrics(document):
    graphs = list(ge.iter_graphs(document))

    record = {
        "graphs_in_dump": len(graphs),
        "phase_node_counts": [
            {
                "phase": ge.phase_name(graph["name"]),
                "graph_type": graph["graph_type"],
                "group_path": graph["path"],
                "node_count": len(graph["graph"]["nodes"]),
            }
            for graph in graphs
        ],
    }

    try:
        record["selected_phase"] = ge.select_unit_graph(
            document, PHASE
        )
        record["status"] = "AVAILABLE"

    except ge.EvidenceError as error:
        record["status"] = error.reason
        record["detail"] = error.detail
        record["selected_phase"] = None

        candidates = graphs

        if any(g["graph_type"] is not None for g in graphs):
            candidates = [
                g for g in graphs
                if g["graph_type"] == ge.IR_GRAPH_TYPE
            ]

        record["phase_candidates"] = [
            {
                "phase": ge.phase_name(graph["name"]),
                "graph_type": graph["graph_type"],
                "group_path": graph["path"],
                "metrics": ge.graph_metrics(graph["graph"]),
            }
            for graph in candidates
            if ge.phase_name(graph["name"]) == PHASE
        ]

    return record


def bytecode_record(root, source):
    record = {
        "source": source.relative_to(root).as_posix(),
        "source_sha256": sha256_file(source),
    }

    try:
        record["histogram"] = ge.parse_bytecode_histogram(
            source.read_text(encoding="utf-8")
        )
    except ge.EvidenceError as error:
        record["histogram"] = {
            "status": "INVALID",
            "reason": error.reason,
            "detail": error.detail,
        }

    return record


def tracked_results(root):
    output = subprocess.check_output(
        ["git", "ls-files", "-z", "--", "results"],
        cwd=root,
    )

    return [
        root / name.decode("utf-8")
        for name in output.split(b"\0")
        if name
    ]


def campaign_name(root, source):
    parts = source.relative_to(root).parts

    if len(parts) < 4 or parts[0] != "results":
        raise ValueError(f"Unknown campaign layout: {source}")

    return "/".join(parts[1:3])


def collect(root, sources):
    campaigns = {}

    for source in sorted(sources):
        is_graph = source.name.endswith(".filter.json.gz")
        is_bytecode = source.name == "bytecode-histogram.log"

        if not is_graph and not is_bytecode:
            continue

        name = campaign_name(root, source)

        campaign = campaigns.setdefault(name, {
            "schema": SCHEMA_VERSION,
            "campaign": name,
            "graph_evidence": [],
            "bytecode_evidence": [],
        })

        if is_graph:
            campaign["graph_evidence"].append(
                graph_record(root, source)
            )
        else:
            campaign["bytecode_evidence"].append(
                bytecode_record(root, source)
            )

    return campaigns


def publish(output, campaigns, check=False, compact=False):
    expected = {}

    filename = (
        "results.json.gz" if compact
        else "artifact-metrics.json"
    )

    for name, campaign in sorted(campaigns.items()):
        destination = output / name / filename
        content = json_bytes(campaign)

        expected[destination] = (
            gzip.compress(content, compresslevel=9, mtime=0)
            if compact else content
        )

    if check:
        actual = sorted(output.rglob(filename))

        if actual != sorted(expected):
            raise ValueError("Summary file inventory mismatch")

        for destination, content in expected.items():
            if destination.read_bytes() != content:
                raise ValueError(
                    f"Summary mismatch: {destination}"
                )

    else:
        for destination, content in expected.items():
            if destination.exists():
                if destination.read_bytes() != content:
                    raise ValueError(
                        f"Refusing to overwrite: {destination}"
                    )

        for destination, content in expected.items():
            destination.parent.mkdir(
                parents=True, exist_ok=True
            )
            destination.write_bytes(content)

    return sum(map(len, expected.values()))



def case_identity(document):
    if not isinstance(document, dict):
        return None

    workload = document.get("workload")
    language = document.get("language")

    if (
        isinstance(workload, str)
        and workload
        and language in ("protos", "js", "python", "ruby")
    ):
        return workload, language

    return None


def owner_record(source, documents):
    direct = documents.get(source)

    if direct is not None and case_identity(direct):
        return source, case_identity(direct)

    for parent in source.parents:
        for name in (
            "capture.json",
            "metadata.json",
            "cold-summary.json",
            "unit.json",
            "structural-report.json",
        ):
            candidate = parent / name
            identity = case_identity(documents.get(candidate))

            if identity is not None:
                return candidate, identity

    return None, None


def steady_statistics(document):
    if not isinstance(document, dict):
        return None

    if document.get("measurement_valid") is not True:
        return None

    timing = document.get("timing")

    if not isinstance(timing, dict):
        return None

    samples = timing.get("steady_ns")
    calls = timing.get("sample_calls")

    if (
        not isinstance(samples, list)
        or not samples
        or any(type(value) is not int or value < 0
               for value in samples)
        or type(calls) is not int
        or calls <= 0
    ):
        return None

    return {
        "sample_count": len(samples),
        "calls_per_sample": calls,
        "min_ns_per_call": min(samples) / calls,
        "max_ns_per_call": max(samples) / calls,
        "mean_ns_per_call": statistics.mean(samples) / calls,
        "median_ns_per_call": statistics.median(samples) / calls,
        "population_stddev_ns_per_call": (
            statistics.pstdev(samples) / calls
        ),
    }


def consolidated_campaigns(root, sources, artifacts, revision):
    documents = {}

    for source in sorted(sources):
        if source.suffix == ".json":
            relative = source.relative_to(root)
            documents[relative] = json.loads(
                source.read_text(encoding="utf-8")
            )

    result = {}

    def campaign_for(source):
        name = campaign_name(root, root / source)

        return result.setdefault(name, {
            "schema": SCHEMA_VERSION,
            "kind": "consolidated-benchmark-results",
            "campaign": name,
            "migration_source_revision": revision,
            "cases": {},
            "campaign_records": [],
        })

    def attach(source, category, record):
        campaign = campaign_for(source)
        owner, identity = owner_record(source, documents)

        entry = {
            "category": category,
            "source": source.as_posix(),
            "record": record,
        }

        if owner is not None:
            entry["identity_source"] = owner.as_posix()

        if identity is None:
            campaign["campaign_records"].append(entry)
            return

        workload, language = identity

        records = (
            campaign["cases"]
            .setdefault(workload, {})
            .setdefault(language, [])
        )

        records.append(entry)

    for source, document in documents.items():
        record = {
            "sha256": sha256_file(root / source),
            "document": document,
        }

        stats = steady_statistics(document)

        if stats is not None:
            record["derived_steady_statistics"] = stats

        attach(source, "original_json", record)

    for campaign in artifacts.values():
        for record in campaign["graph_evidence"]:
            attach(
                Path(record["source"]),
                "graph_metrics",
                record,
            )

        for record in campaign["bytecode_evidence"]:
            attach(
                Path(record["source"]),
                "bytecode_metrics",
                record,
            )

    return result


def consolidated_inventory(campaigns):
    counts = {
        "original_json": 0,
        "graph_metrics": 0,
        "bytecode_metrics": 0,
        "unassigned_graph_metrics": 0,
        "unassigned_bytecode_metrics": 0,
        "case_language_groups": 0,
    }

    seen = set()

    for campaign in campaigns.values():
        entries = list(campaign["campaign_records"])

        for entry in campaign["campaign_records"]:
            category = entry["category"]

            if category in ("graph_metrics", "bytecode_metrics"):
                counts["unassigned_" + category] += 1

        for languages in campaign["cases"].values():
            for records in languages.values():
                counts["case_language_groups"] += 1
                entries.extend(records)

        for entry in entries:
            category = entry["category"]
            key = category, entry["source"]

            if key in seen:
                raise ValueError(f"Duplicate evidence: {key}")

            seen.add(key)
            counts[category] += 1

    return counts


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--output",
        type=Path,
        required=True,
    )
    parser.add_argument(
        "--check",
        action="store_true",
    )

    parser.add_argument(
        "--consolidate",
        action="store_true",
    )

    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    output = args.output.resolve()

    sources = tracked_results(root)
    campaigns = collect(root, sources)

    graph_records = [
        record
        for campaign in campaigns.values()
        for record in campaign["graph_evidence"]
    ]

    bytecode_records = [
        record
        for campaign in campaigns.values()
        for record in campaign["bytecode_evidence"]
    ]

    if not graph_records:
        raise ValueError("No tracked graph evidence found")

    if args.consolidate:
        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            text=True,
        ).strip()

        campaigns = consolidated_campaigns(
            root, sources, campaigns, revision
        )

        counts = consolidated_inventory(campaigns)

        expected_json = sum(
            source.suffix == ".json" for source in sources
        )

        expected = {
            "original_json": expected_json,
            "graph_metrics": len(graph_records),
            "bytecode_metrics": len(bytecode_records),
        }

        for key, count in expected.items():
            if counts[key] != count:
                raise ValueError(
                    f"Inventory mismatch: {key}: "
                    f"{counts[key]} != {count}"
                )

        print("CONSOLIDATED_INVENTORY:", json.dumps(
            counts, sort_keys=True
        ))

    size = publish(
        output,
        campaigns,
        check=args.check,
        compact=args.consolidate,
    )

    print("CAMPAIGNS:", len(campaigns))
    print("GRAPH_ARTIFACTS:", len(graph_records))
    print("BYTECODE_ARTIFACTS:", len(bytecode_records))
    print("SUMMARY_BYTES:", size)

    statuses = {}

    for record in graph_records:
        status = record["status"]
        statuses[status] = statuses.get(status, 0) + 1

    print("GRAPH_STATUSES:", json.dumps(
        statuses, sort_keys=True
    ))

    statuses = {}

    for record in bytecode_records:
        status = record["histogram"]["status"]
        statuses[status] = statuses.get(status, 0) + 1

    print("BYTECODE_STATUSES:", json.dumps(
        statuses, sort_keys=True
    ))

    print(
        "SUMMARY_VERIFICATION=PASS"
        if args.check
        else "SUMMARY_GENERATION=PASS"
    )


if __name__ == "__main__":
    main()
