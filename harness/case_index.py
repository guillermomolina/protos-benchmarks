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

"""Build results/current-case-index.json.gz from tracked retained results.

The index maps campaign -> workload -> language -> evidence entries. Each
entry names a tracked file under results/ and its category; timing summaries
also carry derived steady-state statistics. Only Git-tracked files are
indexed, so newly retained evidence must be staged before regeneration.
The output is deterministic and reproduces the original PERF051 index
byte-for-byte for the campaigns that existed at migration time.
"""

from __future__ import annotations

import argparse
import gzip
import json
import subprocess
from pathlib import Path

import retained_results as rr


SCHEMA_VERSION = 1
INDEX_PATH = Path("results/current-case-index.json.gz")

CATEGORY_ORDER = {
    "original_json": 0,
    "graph_metrics": 1,
    "bytecode_metrics": 2,
}


def category(source):
    if source.suffix == ".json":
        return "original_json"

    if source.name.endswith(".metrics.json.gz"):
        return "graph_metrics"

    if source.name == "bytecode-histogram.log":
        return "bytecode_metrics"

    return None


def tracked_results(root):
    output = subprocess.check_output(
        ["git", "ls-files", "-z", "--", "results"],
        cwd=root,
    )

    return [
        Path(name.decode("utf-8"))
        for name in output.split(b"\0")
        if name
    ]


def build_index(root, sources, revision):
    documents = {
        source: json.loads((root / source).read_text(encoding="utf-8"))
        for source in sources
        if source.suffix == ".json"
    }

    campaigns = {}

    ordered = sorted(
        sources,
        key=lambda source: (
            CATEGORY_ORDER.get(category(source), len(CATEGORY_ORDER)),
            source,
        ),
    )

    for source in ordered:
        if len(source.parts) < 4 or source.parts[0] != "results":
            continue

        campaign = campaigns.setdefault("/".join(source.parts[1:3]), {})
        kind = category(source)

        if kind is None:
            continue

        _, identity = rr.owner_record(source, documents)

        if identity is None:
            continue

        entry = {"category": kind, "source": source.as_posix()}

        if kind == "original_json":
            statistics = rr.steady_statistics(documents[source])

            if statistics is not None:
                entry["steady_statistics"] = statistics

        workload, language = identity
        (
            campaign
            .setdefault(workload, {})
            .setdefault(language, [])
            .append(entry)
        )

    return {
        "campaigns": campaigns,
        "migration_source_revision": revision,
        "schema": SCHEMA_VERSION,
    }


def encode(index):
    text = json.dumps(
        index,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ) + "\n"

    return gzip.compress(text.encode("utf-8"), compresslevel=9, mtime=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="fail if the committed index differs from the tracked results",
    )
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    sources = tracked_results(root)

    dirty = subprocess.run(
        [
            "git", "diff", "--quiet", "--", "results",
            ":(exclude)" + INDEX_PATH.as_posix(),
        ],
        cwd=root,
    ).returncode != 0

    if dirty:
        raise SystemExit(
            "CASE_INDEX_REFUSED=tracked results have unstaged changes"
        )

    destination = root / INDEX_PATH
    revision = None

    if args.check:
        current = json.loads(gzip.decompress(destination.read_bytes()))
        revision = current["migration_source_revision"]
    else:
        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            text=True,
        ).strip()

    index = build_index(root, sources, revision)
    content = encode(index)

    entries = sum(
        len(records)
        for campaign in index["campaigns"].values()
        for languages in campaign.values()
        for records in languages.values()
    )

    print("CAMPAIGNS=" + str(len(index["campaigns"])))
    print("ENTRIES=" + str(entries))

    if args.check:
        if destination.read_bytes() != content:
            raise SystemExit("CASE_INDEX_CURRENT=NO")

        print("CASE_INDEX_CURRENT=YES")
        return

    destination.write_bytes(content)
    print("CASE_INDEX_WRITTEN=" + INDEX_PATH.as_posix())


if __name__ == "__main__":
    main()
