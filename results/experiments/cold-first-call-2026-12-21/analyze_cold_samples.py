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

"""Attribute JFR execution samples taken during the first (cold) call.

Usage:
  jfr print --json --stack-depth 512 --events jdk.ExecutionSample \
      recordings/<file>.jfr > <file>.json
  python3 analyze_cold_samples.py <file>.json [...]

A sample belongs to the cold call when its stack contains
MeasurementEngine.run at line 153, the single direct invocation of the
cold call at harness revision 014ba808; warmup and steady calls go
through invokeRepeated instead. Frames below that call are discarded.
"""

import collections
import json
import sys

COLD_METHOD = "MeasurementEngine.run"
COLD_LINE = 153


def short(frame):
    name = frame["method"]["type"]["name"].replace("/", ".")
    return name.split(".")[-1] + "." + frame["method"]["name"]


def full(frame):
    return frame["method"]["type"]["name"].replace("/", ".") + "." + frame["method"]["name"]


def cold_frames(event):
    stack = event["values"].get("stackTrace")
    if not stack:
        return None
    frames = stack["frames"]
    for index, frame in enumerate(frames):
        if short(frame) == COLD_METHOD and frame.get("lineNumber") == COLD_LINE:
            return frames[:index]
    return None


def main(paths):
    total = 0
    frame_types = collections.Counter()
    top = collections.Counter()
    inclusive = collections.Counter()
    for path in paths:
        for event in json.load(open(path))["recording"]["events"]:
            frames = cold_frames(event)
            if not frames:
                continue
            total += 1
            frame_types[frames[0].get("type")] += 1
            top[full(frames[0])] += 1
            for name in {full(frame) for frame in frames}:
                inclusive[name] += 1
    print(f"cold samples: {total}")
    print("top frame type:", dict(frame_types))
    print("\nself (top frame):")
    for name, count in top.most_common(20):
        print(f"{count:5} {count / total:6.1%} {name}")
    print("\ninclusive:")
    for name, count in inclusive.most_common(60):
        print(f"{count:5} {count / total:6.1%} {name}")


if __name__ == "__main__":
    main(sys.argv[1:])
