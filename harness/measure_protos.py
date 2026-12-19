#!/usr/bin/env python3
# THE LICENSED WORK IS PROVIDED UNDER THE TERMS OF THE ADAPTIVE PUBLIC LICENSE
# ("LICENSE") AS FIRST COMPLETED BY: Guillermo Adrián Molina.
# See LICENSE.TXT at the repository root.

"""Revision-independent Protos measurement driver.

The harness is a measuring instrument; a Protos revision is data. This driver
measures exactly the checkout given by ``--dir`` and never obtains another
product revision: it has no revision/commit/tag/checkout option and runs only
read-only Git commands (see ``GIT_READ_ONLY``).

Flow for one batch:

    identify product (HEAD, version, clean state, Core hash)
      -> identify harness producer (Git HEAD, dirty, exact source hashes)
      -> skip if an equivalent valid result already exists (unless --remeasure)
      -> build product classes / resolve classpath
      -> compile the selected surface adapter against that classpath
         (cached under .work/embedded; the cache is never evidence)
      -> correctness -> timing -> optional steady-bounded JFR
      -> re-verify product and harness identity
      -> atomically promote a staging directory into the output

Surfaces, workloads and measurement policy are data (``harness/policy/cases.json``
and ``cases/catalog.json``). A new Protos revision never requires editing
this file or any adapter source.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import platform
import re
import resource
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import measurement_support as jvm_matrix
import measurement_support as jvm_runtime
import workload_catalog

ROOT = Path(__file__).resolve().parent.parent
HARNESS_DIR = ROOT / "harness"
CASES = HARNESS_DIR / "policy" / "cases.json"
EMBEDDED_CACHE = ROOT / ".work" / "embedded"

SCHEMA_VERSION = 2
OUTPUT_MARKER = ".measure-protos-output"
STAGING = ".staging"
STAGES = ("reference", "smoke")
PROFILES = ("none", "jfr")
PEER_LANGUAGES = ("js", "python", "ruby")

# The only Git subcommands this driver may run. None of them changes a
# working tree, an index or a ref; in particular checkout, reset, clone,
# fetch, worktree, switch, restore, stash and clean are impossible here.
GIT_READ_ONLY = frozenset({"rev-parse", "status", "diff", "ls-files", "show"})

EXIT_OK = 0
EXIT_INVALID = 1
EXIT_USAGE = 2
EXIT_SURFACE_UNSUPPORTED = 3


class UsageError(Exception):
    pass


class SurfaceUnsupported(Exception):
    def __init__(self, surface: str, reason: str) -> None:
        super().__init__(reason)
        self.surface = surface
        self.reason = reason


class InvalidMeasurement(Exception):
    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


# ---------------------------------------------------------------------------
# Small helpers


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return jvm_runtime.sha256_file(path)


def sha256_json(value: object) -> str:
    return sha256_bytes(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    )


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def emit(key: str, value: object) -> None:
    print(f"{key}={value}", flush=True)


def git(repo: Path, *args: str, binary: bool = False) -> str | bytes:
    if not args or args[0] not in GIT_READ_ONLY:
        raise RuntimeError(
            "refusing non-read-only git command: git " + " ".join(args)
        )

    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    if binary:
        return result.stdout

    return result.stdout.decode("utf-8", "replace").strip()


def capture_text(command: list[str]) -> str:
    result = subprocess.run(
        command,
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    return result.stdout.strip()


# ---------------------------------------------------------------------------
# Case catalog and policy (data, not code)


def load_cases() -> dict[str, object]:
    data = json.loads(CASES.read_text(encoding="utf-8"))

    if data.get("schema") != 1:
        raise RuntimeError(f"unsupported cases schema in {CASES}")

    return data


def surface_definition(
    cases: dict[str, object],
    surface: str,
) -> dict[str, object]:
    surfaces = cases["surfaces"]
    assert isinstance(surfaces, dict)

    if surface not in surfaces:
        raise UsageError(
            f"unknown surface {surface!r}; expected one of "
            + ", ".join(sorted(surfaces))
        )

    return surfaces[surface]


def resolve_policy(
    cases: dict[str, object],
    workload: str,
    stage: str,
    kind: str,
    overrides: dict[str, int | None],
) -> dict[str, object]:
    """Merges default and per-workload policy for one stage/kind.

    ``sample_calls`` falls back to the workload catalog's
    ``jvm_sample_calls`` when the case policy does not set it.
    """
    policy = cases["policy"]
    assert isinstance(policy, dict)

    merged: dict[str, object] = {}
    merged.update(policy["default"][stage][kind])
    merged.update(
        policy.get("workloads", {})
        .get(workload, {})
        .get(stage, {})
        .get(kind, {})
    )

    if "sample_calls" not in merged:
        merged["sample_calls"] = workload_catalog.jvm_sample_calls(workload)

    source = "case-policy"

    for name, value in overrides.items():
        if value is not None:
            merged[name] = value
            source = "cli-override"

    for name in ("warmup_iterations", "steady_iterations", "sample_calls"):
        value = merged.get(name)
        minimum = 0 if name == "warmup_iterations" else 1

        if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
            raise UsageError(f"invalid {kind} policy {name}={value!r}")

    result = {
        "warmup_iterations": merged["warmup_iterations"],
        "steady_iterations": merged["steady_iterations"],
        "sample_calls": merged["sample_calls"],
        "source": source,
    }

    if kind == "timing":
        result["selection"] = "minimum-observed-steady-v1"

        # Independent timing JVM processes per measurement. Each process
        # applies the per-process selection above; with more than one, the
        # reported value is the process whose minimum is the lower median of
        # all process minima, so process-level variation stays visible.
        forks = merged.get("forks", 1)

        if not isinstance(forks, int) or isinstance(forks, bool) or forks < 1:
            raise UsageError(f"invalid {kind} policy forks={forks!r}")

        result["forks"] = forks

        if forks > 1:
            result["fork_selection"] = "lower-median-fork-minimum-v1"

    return result


# ---------------------------------------------------------------------------
# Product identity


def maven_project(repo: Path) -> dict[str, str]:
    version, graalvm_version = jvm_runtime.project_properties(repo)

    root = ET.parse(repo / "pom.xml").getroot()
    namespace = root.tag.split("}", 1)[0] + "}" if root.tag.startswith("{") else ""
    release = root.findtext(
        f"{namespace}properties/{namespace}maven.compiler.release", ""
    ).strip()

    return {
        "version": version,
        "graalvm_version": graalvm_version,
        "maven_compiler_release": release,
    }


def source_state(repo: Path) -> dict[str, object]:
    """Tracked and untracked source state of a checkout.

    Ignored build output (for example ``target/``) is outside this state, so
    building the product does not change it.
    """
    head = str(git(repo, "rev-parse", "HEAD"))
    porcelain = str(git(repo, "status", "--porcelain", "--untracked-files=all"))
    tracked_diff = git(repo, "diff", "HEAD", "--binary", binary=True)
    untracked = [
        line
        for line in str(
            git(repo, "ls-files", "--others", "--exclude-standard")
        ).splitlines()
        if line
    ]

    digest = hashlib.sha256()
    digest.update(head.encode() + b"\0")
    digest.update(porcelain.encode() + b"\0")
    digest.update(tracked_diff + b"\0")

    for name in sorted(untracked):
        digest.update(name.encode() + b"\0")
        path = repo / name

        if path.is_file():
            digest.update(path.read_bytes())

        digest.update(b"\0")

    return {
        "head": head,
        "clean": not porcelain,
        "porcelain": porcelain,
        "state_sha256": digest.hexdigest(),
    }


def product_identity(repo: Path) -> dict[str, object]:
    if not (repo / ".git").exists():
        raise UsageError(f"--dir is not a Git checkout: {repo}")

    if not (repo / "pom.xml").is_file():
        raise UsageError(f"--dir has no pom.xml: {repo}")

    core = repo / "protos" / "lib" / "core"

    if not core.is_dir():
        raise UsageError(f"--dir has no Protos Core at {core}")

    state = source_state(repo)

    return {
        "directory": str(repo),
        "revision": state["head"],
        "clean": state["clean"],
        "porcelain": state["porcelain"],
        "source_state_sha256": state["state_sha256"],
        **maven_project(repo),
        "pom_sha256": sha256_file(repo / "pom.xml"),
        "core_root": str(core),
        "core_sha256": jvm_runtime.sha256_tree(core),
    }


def compare_product(
    before: dict[str, object],
    after: dict[str, object],
) -> list[str]:
    return [
        name
        for name in (
            "revision",
            "source_state_sha256",
            "version",
            "pom_sha256",
            "core_sha256",
        )
        if before.get(name) != after.get(name)
    ]


# ---------------------------------------------------------------------------
# Harness producer identity


def producer_files(
    cases: dict[str, object],
    surface_def: dict[str, object],
    workload: str,
    language: str,
) -> list[Path]:
    files = [
        Path(__file__).resolve(),
        HARNESS_DIR / "measurement_support.py",
        HARNESS_DIR / "workload_catalog.py",
        ROOT / "cases" / "catalog.json",
        ROOT / "benchmark.py",
        CASES,
        *(HARNESS_DIR / item for item in cases["engine_sources"]),
        *(HARNESS_DIR / item for item in surface_def["sources"]),
        workload_catalog.source_for(workload, language),
    ]

    if surface_def["classpath"] == "peer":
        files.append(HARNESS_DIR / "pom.xml")
        if language == "ruby":
            files.append(HARNESS_DIR / "policy" / "runtimes.json")
            files.append(HARNESS_DIR / "policy" / "ruby-peer.pom.xml")
            files.append(HARNESS_DIR / "Containerfile.ruby")

    return sorted(set(path.resolve() for path in files))


def producer_name(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def producer_hashes(files: list[Path]) -> dict[str, str]:
    return {producer_name(path): sha256_file(path) for path in files}


def harness_identity(files: list[Path]) -> dict[str, object]:
    status = str(git(ROOT, "status", "--porcelain", "--untracked-files=all"))

    return {
        "git_head": str(git(ROOT, "rev-parse", "HEAD")),
        "dirty": bool(status),
        "porcelain": status,
        "source_sha256": producer_hashes(files),
    }


# ---------------------------------------------------------------------------
# Runtime and host identity


def java_identity() -> dict[str, str]:
    version = capture_text(["java", "-version"])
    settings = capture_text(["java", "-XshowSettings:properties", "-version"])
    properties: dict[str, str] = {}

    for line in settings.splitlines():
        stripped = line.strip()

        if " = " in stripped:
            name, value = stripped.split(" = ", 1)

            if name in {
                "java.home",
                "java.runtime.version",
                "java.vendor.version",
                "java.vm.name",
                "java.vm.version",
            }:
                properties[name] = value

    return {"version_output": version, **properties}


def choose_cpu(requested: int | None) -> tuple[int, list[int], list[int]]:
    allowed = sorted(os.sched_getaffinity(0))

    if requested is None:
        cpu = allowed[0]
    elif requested not in allowed:
        raise UsageError(f"--cpu {requested} is outside affinity {allowed}")
    else:
        cpu = requested

    siblings_file = Path(
        f"/sys/devices/system/cpu/cpu{cpu}/topology/thread_siblings_list"
    )
    siblings = (
        sorted(jvm_matrix.parse_cpu_list(siblings_file.read_text()))
        if siblings_file.exists()
        else [cpu]
    )

    return cpu, siblings, allowed


# Host CPU time used by other processes during timing, in CPUs averaged
# over the timing wall time. Above this the host was busy: the measurement
# stays valid but is not reference-eligible and is never reused.
FOREIGN_CPU_LIMIT = 0.75


def host_busy_cpu_seconds() -> float | None:
    """Host-wide non-idle CPU seconds from /proc/stat (None if unavailable)."""
    try:
        fields = Path("/proc/stat").read_text(encoding="ascii").split("\n", 1)[0].split()
    except OSError:
        return None

    if not fields or fields[0] != "cpu" or len(fields) < 5:
        return None

    # user nice system idle iowait irq softirq steal; guest time is already
    # included in user and nice.
    values = [int(value) for value in fields[1:9]]
    idle = values[3] + (values[4] if len(values) > 4 else 0)
    return (sum(values) - idle) / os.sysconf("SC_CLK_TCK")


def children_cpu_seconds() -> float:
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return usage.ru_utime + usage.ru_stime


def host_load_start() -> dict[str, float | None]:
    return {
        "wall": time.monotonic(),
        "host": host_busy_cpu_seconds(),
        "own": children_cpu_seconds(),
    }


def host_load_finish(start: dict[str, float | None]) -> dict[str, object]:
    wall = time.monotonic() - float(start["wall"])
    host_end = host_busy_cpu_seconds()
    own = children_cpu_seconds() - float(start["own"])

    if start["host"] is None or host_end is None or wall <= 0:
        return {
            "method": "proc-stat-minus-child-rusage-v1",
            "status": "UNAVAILABLE",
            "limit_cpus": FOREIGN_CPU_LIMIT,
        }

    host = host_end - float(start["host"])
    foreign = max(0.0, host - own) / wall

    return {
        "method": "proc-stat-minus-child-rusage-v1",
        "wall_seconds": wall,
        "host_busy_cpu_seconds": host,
        "measurement_cpu_seconds": own,
        "foreign_cpus": foreign,
        "limit_cpus": FOREIGN_CPU_LIMIT,
        "status": "IDLE" if foreign <= FOREIGN_CPU_LIMIT else "BUSY",
    }


def choose_second_core_cpu(
    cpu: int, siblings: list[int], allowed: list[int]
) -> int:
    """Lowest allowed CPU on a different physical core than ``cpu``.

    Measurement JVMs run on ``cpu`` plus this CPU, so JIT compiler, GC and
    other runtime threads do not have to share one core with the measured
    guest. An SMT sibling of ``cpu`` would still share that core.
    """
    for candidate in allowed:
        if candidate in siblings:
            continue

        siblings_file = Path(
            f"/sys/devices/system/cpu/cpu{candidate}/topology/thread_siblings_list"
        )

        if siblings_file.exists() and cpu in jvm_matrix.parse_cpu_list(
            siblings_file.read_text()
        ):
            continue

        return candidate

    raise UsageError(
        f"measurement needs a second physical core besides CPU {cpu}; "
        f"allowed CPUs: {allowed}"
    )


def host_identity(
    cpu: int,
    siblings: list[int],
    allowed: list[int],
    second_core_cpu: int | None = None,
) -> dict[str, object]:
    jvm_cpus = [cpu] if second_core_cpu is None else [cpu, second_core_cpu]

    return {
        "os": platform.system(),
        "kernel": platform.release(),
        "architecture": platform.machine(),
        "hostname": platform.node(),
        "cpu_model": jvm_matrix.cpu_model(),
        "cpu": cpu,
        "cpu_siblings": siblings,
        "process_affinity": allowed,
        "jvm_cpus": jvm_cpus,
        "affinity_policy": (
            "taskset -c <cpu>"
            if second_core_cpu is None
            else "taskset -c <cpu>,<second-core-cpu>"
        ),
        "container": Path("/.dockerenv").exists()
        or Path("/run/.containerenv").exists(),
    }


def machine_id(host: dict[str, object]) -> str:
    """Readable stable host label derived from already collected identity."""
    model = str(host.get("cpu_model") or "unknown-cpu").lower()
    model = model.replace("(r)", "").replace("(tm)", "")
    slug = re.sub(r"[^a-z0-9]+", "-", model).strip("-")
    slug = re.sub(r"-(cpu|processor)$", "", slug)
    slug = (slug[:64].rstrip("-") or "unknown-cpu")

    hostname = str(host.get("hostname") or "unknown-host").lower()
    suffix = hashlib.sha256(hostname.encode("utf-8")).hexdigest()[:8]

    return f"{slug}-{suffix}"


# ---------------------------------------------------------------------------
# Classpaths and adapter compilation


def build_product(repo: Path, log: Path) -> tuple[Path, str]:
    """Compiles product classes into the checkout's ignored target/ output
    and resolves its dependency classpath. Never edits tracked files."""
    with log.open("a", encoding="utf-8") as stream:
        result = subprocess.run(
            ["mvn", "-q", "-f", str(repo / "pom.xml"), "-DskipTests", "compile"],
            cwd=ROOT,
            text=True,
            stdout=stream,
            stderr=subprocess.STDOUT,
        )

    if result.returncode != 0:
        raise InvalidMeasurement("PRODUCT_BUILD_FAILED", str(log))

    classes = repo / "target" / "classes"

    if not classes.is_dir():
        raise InvalidMeasurement("PRODUCT_CLASSES_MISSING", str(classes))

    cp_file = (
        EMBEDDED_CACHE
        / "classpath"
        / f"{sha256_file(repo / 'pom.xml')}.txt"
    )

    if not cp_file.is_file():
        cp_file.parent.mkdir(parents=True, exist_ok=True)
        partial = cp_file.with_suffix(".partial")

        with log.open("a", encoding="utf-8") as stream:
            result = subprocess.run(
                [
                    "mvn",
                    "-q",
                    "-f",
                    str(repo / "pom.xml"),
                    "dependency:build-classpath",
                    f"-Dmdep.outputFile={partial}",
                ],
                cwd=ROOT,
                text=True,
                stdout=stream,
                stderr=subprocess.STDOUT,
            )

        if result.returncode != 0 or not partial.is_file():
            raise InvalidMeasurement("PRODUCT_CLASSPATH_FAILED", str(log))

        partial.replace(cp_file)

    dependency_cp = cp_file.read_text(encoding="utf-8").strip()

    if not dependency_cp:
        raise InvalidMeasurement("PRODUCT_CLASSPATH_EMPTY", str(cp_file))

    return classes, dependency_cp


def dependency_classpath_ready(value: str) -> bool:
    """All classpath entries must exist in the current execution environment."""
    entries = value.split(os.pathsep)
    return bool(value) and all(
        entry and Path(entry).exists() for entry in entries
    )


def peer_classpath(
    requested_version: str | None = None,
    *,
    offline: bool = True,
    language: str = "js",
) -> tuple[str, str]:
    """Resolve a peer with the existing Maven cache protocol."""
    graal = jvm_runtime.harness_graalvm_version()

    if language not in PEER_LANGUAGES:
        raise UsageError(f"Unknown peer language: {language}")

    if language == "ruby":
        spec = jvm_runtime.ruby_runtime_spec()
        version = requested_version or spec["version"]
        if version != spec["version"]:
            raise UsageError(
                f"RUBY_TRUFFLE_VERSION_INCOMPATIBLE: {version}"
            )
        image_cp = os.environ.get("PROTOS_RUBY_IMAGE_CLASSPATH", "")
        if not image_cp or not Path(image_cp).is_file():
            raise UsageError(
                "RUBY_NOT_PREPARED: select the Ruby image; "
                "run make image-build-ruby"
            )
        dependency_cp = Path(image_cp).read_text(encoding="utf-8").strip()
        if not dependency_classpath_ready(dependency_cp):
            raise UsageError("RUBY_IMAGE_CLASSPATH_INVALID")
        jvm_runtime.verify_ruby_classpath(
            dependency_cp, version, spec["truffle_version"]
        )
        return version, dependency_cp
    else:
        version = requested_version or graal
        peer_root = EMBEDDED_CACHE / "peer-classpath" / version
        expected = jvm_runtime.peer_pom(version)

    if not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", version
    ):
        raise UsageError(f"Invalid peer version: {version!r}")

    peer_root.mkdir(parents=True, exist_ok=True)
    pom = peer_root / "pom.xml"
    cp_file = peer_root / "classpath.txt"

    pom_changed = (
        not pom.is_file()
        or pom.read_text(encoding="utf-8") != expected
    )
    dependency_cp = (
        cp_file.read_text(encoding="utf-8").strip()
        if cp_file.is_file() else ""
    )
    ready = dependency_classpath_ready(dependency_cp)

    if language == "ruby" and offline and (
        pom_changed or not ready
    ):
        raise UsageError(
            "RUBY_NOT_PREPARED: run peer-prepare LANGUAGE=ruby"
        )

    if pom_changed or not ready:
        with tempfile.TemporaryDirectory(
            prefix="peer-classpath-", dir=peer_root
        ) as staging:
            staged_pom = Path(staging) / "pom.xml"
            built = Path(staging) / "classpath.txt"
            staged_pom.write_text(expected, encoding="utf-8")

            command = [
                "mvn",
                *(["-o"] if offline else []),
                *(["-U"] if language == "ruby" and not offline else []),
                "-q", "-f", str(staged_pom),
                "dependency:build-classpath",
                f"-Dmdep.outputFile={built}",
            ]

            if language == "ruby":
                result = subprocess.run(
                    command, cwd=ROOT,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    check=False,
                )
                log = peer_root / "prepare.log"
                log.write_text(
                    result.stdout, encoding="utf-8"
                )
                if result.returncode:
                    raise UsageError(
                        f"RUBY_MAVEN_RESOLUTION_FAILED: {log}"
                    )
            else:
                subprocess.run(command, cwd=ROOT, check=True)

            if not built.is_file():
                raise InvalidMeasurement(
                    "PEER_CLASSPATH_MISSING", str(built)
                )

            resolved = built.read_text(
                encoding="utf-8"
            ).strip()

            if not dependency_classpath_ready(resolved):
                raise InvalidMeasurement(
                    "PEER_CLASSPATH_UNRESOLVED", str(built)
                )

            if language == "ruby":
                jvm_runtime.verify_ruby_classpath(
                    resolved, version, graal
                )

            built.replace(cp_file)
            if pom_changed:
                staged_pom.replace(pom)
            dependency_cp = resolved

    if language == "ruby":
        jvm_runtime.verify_ruby_classpath(
            dependency_cp, version, graal
        )

    return version, dependency_cp


def adapter_sources(
    cases: dict[str, object],
    surface_def: dict[str, object],
) -> list[Path]:
    return [
        HARNESS_DIR / item
        for item in [*cases["engine_sources"], *surface_def["sources"]]
    ]


def adapter_source_sha256(sources: list[Path]) -> str:
    return sha256_json(
        {str(path.relative_to(HARNESS_DIR)): sha256_file(path) for path in sources}
    )


def run_javac(classpath: str, sources: list[Path], destination: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            "javac",
            "-proc:none",
            "-d",
            str(destination),
            "-cp",
            classpath,
            *map(str, sources),
        ],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )


def class_file(classes: Path, main_class: str) -> Path:
    return classes / (main_class.replace(".", "/") + ".class")


def compile_adapter(
    surface: str,
    surface_def: dict[str, object],
    sources: list[Path],
    owner: str,
    compile_classpath: str,
    identity: dict[str, object],
) -> dict[str, object]:
    """Returns the cache entry for one surface adapter, compiling it when
    the exact entry is absent or does not validate.

    ``owner`` is the Protos revision (or a peer runtime label); ``identity``
    holds every material input. The cache is disposable: deleting it loses
    no evidence, and it never holds product sources.
    """
    source_sha = adapter_source_sha256(sources)
    entry = EMBEDDED_CACHE / owner / surface / source_sha
    classes = entry / "classes"
    stamp = entry / "identity.json"
    expected = {
        **identity,
        "surface": surface,
        "adapter_source_sha256": source_sha,
        "main_class": surface_def["main_class"],
    }
    main_class_file = class_file(classes, str(surface_def["main_class"]))

    if stamp.is_file() and main_class_file.is_file():
        try:
            if json.loads(stamp.read_text(encoding="utf-8")) == expected:
                return {
                    "status": "reused",
                    "path": str(entry),
                    "classes": classes,
                    "identity_sha256": sha256_json(expected),
                    "adapter_source_sha256": source_sha,
                    "classes_sha256": jvm_runtime.sha256_tree(classes),
                }
        except json.JSONDecodeError:
            pass

    shutil.rmtree(entry, ignore_errors=True)
    entry.mkdir(parents=True, exist_ok=True)
    building = entry / "classes.partial"
    building.mkdir()

    result = run_javac(compile_classpath, sources, building)

    if result.returncode != 0:
        shutil.rmtree(entry, ignore_errors=True)
        errors = [
            line.strip()
            for line in result.stdout.splitlines()
            if "error:" in line or "symbol:" in line or "location:" in line
        ]
        raise SurfaceUnsupported(
            surface,
            " | ".join(errors[:6]) or result.stdout.strip()[:500],
        )

    building.rename(classes)

    if not main_class_file.is_file():
        raise InvalidMeasurement("ADAPTER_CLASS_MISSING", str(main_class_file))

    write_json(stamp, expected)

    return {
        "status": "compiled",
        "path": str(entry),
        "classes": classes,
        "identity_sha256": sha256_json(expected),
        "adapter_source_sha256": source_sha,
        "classes_sha256": jvm_runtime.sha256_tree(classes),
    }


def prepare_surface_runtime(
    cases: dict[str, object],
    surface: str,
    surface_def: dict[str, object],
    language: str,
    product_dir: Path | None,
    product_before: dict[str, object] | None,
    metadata: dict[str, object],
    raw: Path,
    requested_peer_version: str | None = None,
) -> dict[str, object]:
    """Builds/resolves the exact runtime classpath for one surface and
    compiles its adapter. Records cache and runtime identity in ``metadata``.
    Shared by every driver that executes a surface (timing, graphs)."""
    # Classpath of the exact runtime being measured.
    if language == "protos":
        assert product_dir is not None and product_before is not None
        classes, dependency_cp = build_product(product_dir, raw / "product-build.log")
        product_classes_sha = jvm_runtime.sha256_tree(classes)
        compile_cp = os.pathsep.join([str(classes), dependency_cp])
        owner = str(product_before["revision"])
        cache_identity = {
            "protos_revision": product_before["revision"],
            "protos_source_state_sha256": product_before["source_state_sha256"],
            "product_classes_sha256": product_classes_sha,
            "dependency_classpath_sha256": sha256_bytes(dependency_cp.encode()),
            "java_home": metadata["java"].get("java.home"),
            "java_runtime_version": metadata["java"].get("java.runtime.version"),
        }
        metadata["product_classes_sha256"] = product_classes_sha
        metadata["dependency_classpath_sha256"] = cache_identity[
            "dependency_classpath_sha256"
        ]
        system_properties: list[str] = []
        core_arg = str(product_before["core_root"])
    else:
        peer_version, dependency_cp = peer_classpath(
            requested_peer_version, language=language
        )
        classes = None
        compile_cp = dependency_cp
        owner = (
            f"peer-ruby-{peer_version}-graal-"
            f"{jvm_runtime.ruby_runtime_spec()['graalvm_version']}"
            if language == "ruby" else f"peer-{peer_version}"
        )
        cache_identity = {
            "peer_graalvm_version": (
                jvm_runtime.ruby_runtime_spec()["graalvm_version"]
                if language == "ruby" else peer_version
            ),
            "dependency_classpath_sha256": sha256_bytes(dependency_cp.encode()),
            "java_home": metadata["java"].get("java.home"),
            "java_runtime_version": metadata["java"].get("java.runtime.version"),
        }
        metadata["peer_runtime"] = {
            "graalvm_version": (
                jvm_runtime.ruby_runtime_spec()["graalvm_version"]
                if language == "ruby" else peer_version
            ),
            "implementation_version": peer_version,
            "dependency_classpath_sha256": cache_identity[
                "dependency_classpath_sha256"
            ],
            "protos_graalvm_version": (
                product_before["graalvm_version"] if product_before else None
            ),
        }
        if language == "ruby":
            artifacts = jvm_runtime.peer_artifact_manifest(
                dependency_cp
            )
            artifact_hash = sha256_json(artifacts)
            metadata["peer_runtime"].update({
                "truffleruby_version": peer_version,
                "truffle_version": jvm_runtime.ruby_runtime_spec()["truffle_version"],
                "runtime_source": "podman-image-baked-maven-dependencies",
                "maven_coordinate": "dev.truffleruby:truffleruby",
                "artifact_manifest_sha256": artifact_hash,
                "artifacts": artifacts,
            })
            cache_identity["ruby_artifact_manifest_sha256"] = (
                artifact_hash
            )
        system_properties = [f"-Dprotos.benchmarks.peer.language={language}"]
        core_arg = "-"

    sources = adapter_sources(cases, surface_def)
    adapter = compile_adapter(
        surface, surface_def, sources, owner, compile_cp, cache_identity
    )
    emit("SURFACE_SUPPORTED", "YES")
    emit("ADAPTER_CACHE", adapter["status"])
    emit("ADAPTER_CACHE_PATH", adapter["path"])
    metadata["adapter_source_sha256"] = adapter["adapter_source_sha256"]
    metadata["compiled_driver_cache"] = {
        "status": adapter["status"],
        "path": adapter["path"],
        "identity": {**cache_identity, "surface": surface},
        "identity_sha256": adapter["identity_sha256"],
        "classes_sha256": adapter["classes_sha256"],
        "is_evidence": False,
    }

    runtime_cp = os.pathsep.join(
        [str(adapter["classes"]), *([str(classes)] if classes else []), dependency_cp]
    )
    main_class = str(surface_def["main_class"])

    return {
        "runtime_cp": runtime_cp,
        "main_class": main_class,
        "system_properties": system_properties,
        "core_arg": core_arg,
        "classes": classes,
    }


# ---------------------------------------------------------------------------
# Process execution


def java_command(
    runtime_classpath: str,
    main_class: str,
    system_properties: list[str],
    jvm_options: list[str],
    arguments: list[str],
    cpu: int | str | None,
) -> list[str]:
    command = [
        "java",
        *jvm_options,
        *system_properties,
        "-cp",
        runtime_classpath,
        main_class,
        *arguments,
    ]

    if cpu is None:
        return command

    return ["taskset", "-c", str(cpu), *command]


def run_logged(command: list[str], log: Path) -> tuple[int, str]:
    result = subprocess.run(
        command,
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(
        "$ " + " ".join(command) + "\n" + result.stdout,
        encoding="utf-8",
    )
    return result.returncode, result.stdout


def output_result(output: str) -> str | None:
    value = None

    for line in output.splitlines():
        if line.startswith("result="):
            value = line.split("=", 1)[1]

    return value


def timing_summary(parsed: dict[str, object]) -> dict[str, object]:
    steady = [int(value) for value in parsed["steady_ns"]]
    sample_calls = int(parsed["sample_calls"])
    p50 = float(statistics.median(steady))

    return {
        "setup_ns": parsed["setup_ns"],
        "cold_ns": parsed["cold_ns"],
        "warmup_ns": parsed["warmup_ns"],
        "steady_ns": steady,
        "sample_calls": sample_calls,
        "steady_p50_ns": p50,
        "steady_min_ns": min(steady),
        "steady_max_ns": max(steady),
        "steady_amortized_p50_ns_per_call": p50 / sample_calls,
        "steady_amortized_min_ns_per_call": min(steady) / sample_calls,
    }


# ---------------------------------------------------------------------------
# Output directory management


def prepare_output(output: Path) -> None:
    marker = output / OUTPUT_MARKER

    if output.exists():
        if not output.is_dir():
            raise UsageError(f"--output is not a directory: {output}")

        if any(output.iterdir()) and not marker.is_file():
            raise UsageError(
                "--output exists, is not empty and was not created by "
                f"measure_protos.py; refusing to write into it: {output}"
            )

    output.mkdir(parents=True, exist_ok=True)

    if not marker.is_file():
        marker.write_text(
            "Created by harness/measure_protos.py. "
            "Each <case>/<run-id>/metadata.json is authoritative.\n",
            encoding="utf-8",
        )


def case_id(language: str, surface: str, workload: str, stage: str, profile: str) -> str:
    return f"{language}-{surface}--{workload}--{stage}-{profile}"


def temperature_values(timing: object) -> tuple[int, float] | None:
    """Validate both captured phases before admitting result reuse."""
    if not isinstance(timing, dict):
        return None

    cold = timing.get("cold_ns")
    hot = timing.get("steady_amortized_min_ns_per_call")

    if type(cold) is not int or cold < 0:
        return None

    if type(hot) not in (int, float):
        return None

    if not math.isfinite(float(hot)) or hot < 0:
        return None

    return cold, float(hot)


def emit_temperature(timing: object, temperature: str) -> None:
    values = temperature_values(timing)

    if values is None:
        raise UsageError("measurement has incomplete temperature data")

    cold, hot = values
    emit("TEMPERATURE", temperature)

    if temperature in ("cold", "both"):
        emit("COLD_FIRST_CALL_NS", cold)

    if temperature in ("hot", "both"):
        emit("HOT_STEADY_MIN_NS_PER_CALL", f"{hot:.9f}")


def find_existing(
    output: Path,
    case: str,
    result_key: dict[str, object],
    producer: dict[str, object],
) -> Path | None:
    case_dir = output / case

    if not case_dir.is_dir():
        return None

    for run_dir in sorted(case_dir.iterdir()):
        metadata_file = run_dir / "metadata.json"

        if run_dir.name.endswith(".invalid") or not metadata_file.is_file():
            continue

        try:
            metadata = json.loads(metadata_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue

        recorded_producer = metadata.get("harness")

        if not isinstance(recorded_producer, dict):
            continue

        host_load = metadata.get("host_load")

        # A measurement taken on a busy host is never reused: rerunning on
        # an idle host must measure again.
        if isinstance(host_load, dict) and host_load.get("status") == "BUSY":
            continue

        if (
            metadata.get("measurement_valid") is True
            and metadata.get("result_key") == result_key
            and recorded_producer.get("git_head") == producer["git_head"]
            and recorded_producer.get("source_sha256")
            == producer["source_sha256"]
        ):
            if result_key.get("operation") != "correctness-only":
                summary_file = run_dir / "summary.json"

                try:
                    summary = json.loads(
                        summary_file.read_text(encoding="utf-8")
                    )
                except (OSError, ValueError):
                    continue

                if (
                    not isinstance(summary, dict)
                    or temperature_values(summary.get("timing")) is None
                ):
                    continue

            return run_dir

    return None


def promote(staging: Path, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    final = destination
    suffix = 1

    while final.exists():
        suffix += 1
        final = destination.with_name(f"{destination.name}-{suffix}")

    staging.rename(final)
    return final


# ---------------------------------------------------------------------------
# Producer verification for publication


def verify_producer(run_dir: Path) -> int:
    if not (run_dir / "metadata.json").is_file():
        raise UsageError(f"not a measurement run directory: {run_dir}")

    metadata = json.loads((run_dir / "metadata.json").read_text(encoding="utf-8"))
    recorded = metadata["harness"]["source_sha256"]
    working_mismatch = []
    head_mismatch = []

    for relative, expected in sorted(recorded.items()):
        path = ROOT / relative

        if not path.is_file() or sha256_file(path) != expected:
            working_mismatch.append(relative)

        try:
            blob = git(ROOT, "show", f"HEAD:{relative}", binary=True)
        except subprocess.CalledProcessError:
            head_mismatch.append(relative)
            continue

        if sha256_bytes(blob) != expected:
            head_mismatch.append(relative)

    emit("RUN", run_dir)
    emit("MEASUREMENT_VALID", "YES" if metadata.get("measurement_valid") else "NO")
    emit("PRODUCER_FILES", len(recorded))
    emit("WORKING_TREE_MATCHES_PRODUCER", "NO" if working_mismatch else "YES")

    for relative in working_mismatch:
        emit("WORKING_TREE_MISMATCH", relative)

    emit("HEAD_MATCHES_PRODUCER", "NO" if head_mismatch else "YES")

    for relative in head_mismatch:
        emit("HEAD_MISMATCH", relative)

    return EXIT_OK if not working_mismatch else EXIT_INVALID


# ---------------------------------------------------------------------------
# Batch


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="measure_protos.py",
        description=(
            "Measure exactly the Protos checkout given by --dir. "
            "There is deliberately no option to select a Protos revision."
        ),
    )
    parser.add_argument("--dir", type=Path, help="Protos checkout to measure")
    parser.add_argument(
        "--version",
        help="expected Protos version or selected GraalJS/GraalPy version",
    )
    parser.add_argument("--output", type=Path, help="result directory")
    parser.add_argument(
        "--language",
        default="protos",
        choices=("protos", *PEER_LANGUAGES),
    )
    parser.add_argument(
        "--surface",
        help="Protos uses canonical; "
        "GraalJS, GraalPy and TruffleRuby use executable-value",
    )
    parser.add_argument("--workload")
    parser.add_argument("--stage", default="reference", choices=STAGES)
    parser.add_argument("--profile", default="none", choices=PROFILES)
    parser.add_argument(
        "--temperature",
        choices=("cold", "hot", "both"),
        default="hot",
    )
    parser.add_argument("--correctness-only", action="store_true")
    parser.add_argument("--cpu", type=int)
    parser.add_argument(
        "--diagnostic",
        action="store_true",
        help="collect per-sample JVM diagnostics; never reference-eligible",
    )
    parser.add_argument(
        "--diagnostic-jit",
        action="store_true",
        help="capture JIT logs and JFR sample windows in a diagnostic JVM",
    )
    parser.add_argument(
        "--diagnostic-affinity",
        choices=("A", "C"),
        help="A: all JVM threads CPU0; C: JVM CPU0,1, measured thread CPU0",
    )
    parser.add_argument("--warmup", type=int, help="diagnostic override")
    parser.add_argument("--steady", type=int, help="diagnostic override")
    parser.add_argument("--sample-calls", type=int, help="diagnostic override")
    parser.add_argument(
        "--forks",
        type=int,
        help="override the number of timing JVM processes (never "
        "reference-eligible)",
    )
    parser.add_argument(
        "--jvm-option",
        action="append",
        default=[],
        help="diagnostic JVM option for the timing run (repeatable; "
        "recorded; never reference-eligible)",
    )
    parser.add_argument(
        "--container-image-id",
        help="immutable Podman image ID verified by the host launcher",
    )
    parser.add_argument(
        "--host-hostname",
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--remeasure",
        action="store_true",
        help="measure again even if an equivalent valid result exists; "
        "the existing result is kept",
    )
    parser.add_argument(
        "--allow-dirty-product",
        action="store_true",
        help="allow a dirty Protos checkout (never reference-eligible)",
    )
    parser.add_argument(
        "--prepare-peer",
        action="store_true",
        help="explicitly prepare peer dependencies with network access",
    )
    parser.add_argument(
        "--prepare-product",
        action="store_true",
        help="explicitly prepare Protos build dependencies with network access",
    )
    parser.add_argument(
        "--verify-producer",
        type=Path,
        metavar="RUN_DIR",
        help="only check that the harness files match a run's producer hashes",
    )
    return parser.parse_args(argv)




def prepare_product(args: argparse.Namespace) -> int:
    """Prepare Protos Maven build and classpath without samples."""
    if args.language != "protos" or args.dir is None:
        raise UsageError(
            "PRODUCT_PREPARE_OPTIONS: requires Protos --dir"
        )

    if (
        args.workload is not None
        or args.output is not None
        or args.correctness_only
        or args.remeasure
        or args.diagnostic
        or args.diagnostic_jit
        or args.jvm_option
        or args.prepare_peer
    ):
        raise UsageError(
            "PRODUCT_PREPARE_OPTIONS: preparation does not "
            "accept workload, output or measurement options"
        )

    repository = args.dir.expanduser().resolve()
    before = product_identity(repository)

    if not before["clean"]:
        raise UsageError(
            "PRODUCT_PREPARE_DIRTY: Protos checkout must be clean"
        )

    if (
        args.version is not None
        and args.version != before["version"]
    ):
        raise UsageError(
            "PRODUCT_PREPARE_VERSION_MISMATCH"
        )

    preparation = (
        EMBEDDED_CACHE
        / "product-preparation"
        / str(before["revision"])
    )

    preparation.mkdir(parents=True, exist_ok=True)
    log = preparation / "product-build.log"

    try:
        classes, dependency_cp = build_product(repository, log)
    except InvalidMeasurement as exc:
        emit("PRODUCT_PREPARED", "NO")
        emit("INVALID_REASON", exc.reason)
        emit("PRODUCT_BUILD_LOG", log)
        return EXIT_INVALID

    after = product_identity(repository)
    changed = compare_product(before, after)

    if changed or not after["clean"]:
        emit("PRODUCT_PREPARED", "NO")
        emit("INVALID_REASON", "PRODUCT_CHANGED_DURING_PREPARATION")
        emit("CHANGED_FIELDS", ",".join(changed))
        emit("PRODUCT_BUILD_LOG", log)
        return EXIT_INVALID

    if not dependency_classpath_ready(dependency_cp):
        emit("PRODUCT_PREPARED", "NO")
        emit("INVALID_REASON", "PRODUCT_CLASSPATH_UNRESOLVED")
        emit("PRODUCT_BUILD_LOG", log)
        return EXIT_INVALID

    emit("PRODUCT_PREPARED", "YES")
    emit("PRODUCT_REVISION", before["revision"])
    emit("PRODUCT_VERSION", before["version"])
    emit("PRODUCT_CLASSES", classes)
    emit("CLASSPATH_ENTRIES", len(dependency_cp.split(os.pathsep)))
    emit("PRODUCT_BUILD_LOG", log)
    emit("MEASUREMENTS_EXECUTED", "NO")

    return EXIT_OK


def prepare_peer(args: argparse.Namespace) -> int:
    """Resolve peer dependencies without timing or correctness runs."""
    if args.language not in PEER_LANGUAGES:
        raise UsageError(
            "PEER_PREPARE_LANGUAGE: use js, python or ruby"
        )

    if (
        args.workload is not None
        or args.output is not None
        or args.dir is not None
        or args.correctness_only
        or args.remeasure
    ):
        raise UsageError(
            "PEER_PREPARE_OPTIONS: preparation accepts language "
            "and optional version"
        )

    try:
        version, classpath = peer_classpath(
            args.version,
            offline=(args.language == "ruby"),
            language=args.language,
        )
    except subprocess.CalledProcessError as exc:
        raise UsageError(
            "PEER_PREPARATION_FAILED: Maven dependency resolution failed"
        ) from exc
    except FileNotFoundError as exc:
        raise UsageError(
            "PEER_PREPARATION_FAILED: Maven unavailable"
        ) from exc

    if args.language == "ruby":
        artifacts = jvm_runtime.peer_artifact_manifest(classpath)
        emit("RUBY_ARTIFACT_MANIFEST_SHA256", sha256_json(artifacts))
        emit("RUBY_TRUFFLE_VERSION", jvm_runtime.ruby_runtime_spec()["truffle_version"])
        emit("RUBY_RUNTIME_SOURCE", "IMAGE_BAKED")
    emit("PEER_VERSION_PREPARED", "YES")
    emit("LANGUAGE", args.language)
    emit("IMPLEMENTATION_VERSION", version)
    emit("CLASSPATH_ENTRIES", len(classpath.split(os.pathsep)))

    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)

    try:
        if args.verify_producer is not None:
            return verify_producer(args.verify_producer.resolve())

        if args.prepare_peer:
            return prepare_peer(args)

        if args.prepare_product:
            return prepare_product(args)

        return measure(args)
    except UsageError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except SurfaceUnsupported as exc:
        emit("SURFACE_SUPPORTED", "NO")
        emit("SURFACE", exc.surface)
        emit("REASON", exc.reason)
        return EXIT_SURFACE_UNSUPPORTED


def measure(args: argparse.Namespace) -> int:
    if args.output is None or args.workload is None:
        raise UsageError("--output and --workload are required")

    if (
        args.container_image_id is not None
        and not re.fullmatch(
            r"sha256:[0-9a-f]{64}",
            args.container_image_id,
        )
    ):
        raise UsageError(
            "--container-image-id must be a SHA-256 image identity"
        )

    if args.host_hostname is not None and (
        not args.host_hostname.strip()
        or len(args.host_hostname) > 255
        or "\n" in args.host_hostname
        or "\r" in args.host_hostname
    ):
        raise UsageError("invalid host hostname")

    if args.correctness_only and args.temperature != "hot":
        raise UsageError(
            "--temperature requires a timed measurement"
        )

    if args.correctness_only and (
        args.profile != "none"
        or args.diagnostic
        or args.diagnostic_jit
        or args.diagnostic_affinity
        or args.jvm_option
    ):
        raise UsageError(
            "--correctness-only cannot be combined with profiling or diagnostics"
        )

    if args.version is not None and not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}",
        args.version,
    ):
        raise UsageError(f"invalid implementation version: {args.version!r}")

    if args.diagnostic and args.profile != "none":
        raise UsageError("--diagnostic requires --profile none")

    if args.diagnostic_jit and not args.diagnostic:
        raise UsageError("--diagnostic-jit requires --diagnostic")

    if args.diagnostic_affinity:
        if not args.diagnostic or args.cpu != 0:
            raise UsageError(
                "--diagnostic-affinity requires --diagnostic --cpu 0"
            )

        if platform.system() != "Linux":
            raise UsageError("diagnostic affinity requires Linux")

        required = (
            {0, 1} if args.diagnostic_affinity == "C" else {0}
        )
        available = set(os.sched_getaffinity(0))

        if not required.issubset(available):
            raise UsageError(
                f"required CPUs {sorted(required)} unavailable: "
                f"{sorted(available)}"
            )

        if any(
            option.startswith("-Dprotos.benchmarks.measure.")
            for option in args.jvm_option
        ):
            raise UsageError(
                "diagnostic affinity reserves measurement JVM properties"
            )

    if args.diagnostic_jit and args.jvm_option:
        raise UsageError(
            "--diagnostic-jit uses a fixed JVM trace configuration"
        )

    if args.diagnostic and any(
        option.startswith("-Dprotos.benchmarks.measure.samplesFile=")
        for option in args.jvm_option
    ):
        raise UsageError(
            "diagnostic samplesFile is owned by the measurement driver"
        )

    cases = load_cases()

    try:
        workload_catalog.select_workloads(args.workload)
    except ValueError as exc:
        raise UsageError(str(exc)) from exc

    if args.workload == "all":
        raise UsageError("--workload must name exactly one workload")

    language = args.language

    if language == "protos":
        surface = args.surface or "canonical"
        surface_def = surface_definition(cases, surface)

        if surface_def["language"] != "protos":
            raise UsageError(f"surface {surface!r} is not a Protos surface")

        if args.dir is None:
            raise UsageError("--dir is required for --language protos")
    else:
        surface = args.surface or "executable-value"
        surface_def = surface_definition(cases, surface)

        if surface_def["language"] != "peer":
            raise UsageError(f"surface {surface!r} is not a peer surface")

    product_dir = args.dir.expanduser().resolve() if args.dir is not None else None
    output = args.output.expanduser().resolve()
    overrides = {
        "warmup_iterations": args.warmup,
        "steady_iterations": args.steady,
        "sample_calls": args.sample_calls,
    }
    timing_overrides = {**overrides, "forks": args.forks}
    timing_policy = resolve_policy(
        cases, args.workload, args.stage, "timing", timing_overrides
    )
    single_process = (
        args.profile != "none"
        or args.diagnostic
        or args.diagnostic_jit
        or args.diagnostic_affinity
    )

    if single_process and timing_policy["forks"] > 1:
        if args.forks is not None:
            raise UsageError(
                "--forks cannot be combined with profiling or diagnostics"
            )

        timing_policy["forks"] = 1
        timing_policy.pop("fork_selection", None)
        timing_policy["forks_reason"] = "single-process-profile-or-diagnostic"

    jfr_policy = (
        resolve_policy(cases, args.workload, args.stage, "jfr", overrides)
        if args.profile == "jfr"
        else None
    )
    expected = workload_catalog.expected_result(args.workload)
    source_language = "protos" if language == "protos" else language
    workload_source = workload_catalog.source_for(args.workload, source_language)

    # Product identity immediately before the batch.
    product_before = product_identity(product_dir) if product_dir is not None else None

    if language == "protos":
        assert product_before is not None
        implementation_version = str(product_before["version"])
        if args.version is not None and args.version != implementation_version:
            raise UsageError(
                f"requested Protos version {args.version!r} does not match "
                f"checkout version {implementation_version!r}"
            )
    else:
        if language == "ruby":
            implementation_version = (
                args.version or jvm_runtime.ruby_runtime_spec()["version"]
            )
        else:
            implementation_version = (
                args.version or jvm_runtime.harness_graalvm_version()
            )

    if product_before is not None and not product_before["clean"] and not args.allow_dirty_product:
        raise UsageError(
            "Protos checkout is dirty; accepted reference evidence requires a "
            "clean checkout (use --allow-dirty-product only for diagnostics):\n"
            + str(product_before["porcelain"])
        )

    files = producer_files(cases, surface_def, args.workload, source_language)
    if args.diagnostic:
        files = sorted(set([
            *files,
            (HARNESS_DIR / "measure_diagnostics.py").resolve(),
        ]))
    if args.diagnostic_jit:
        files = sorted(set([
            *files,
            (HARNESS_DIR / "jit_timeline.py").resolve(),
        ]))
    harness_before = harness_identity(files)

    # Resolve the execution identity before result reuse. A changed JVM,
    # container image, host, affinity or CPU cannot reuse older timing.
    cpu, siblings, allowed = choose_cpu(args.cpu)
    # Diagnostic affinity profiles own their CPU layout. Every other
    # measurement JVM gets a second physical core, so background JIT
    # compilation does not compete with the measured guest for one CPU.
    second_core_cpu = (
        None
        if args.diagnostic_affinity
        else choose_second_core_cpu(cpu, siblings, allowed)
    )
    jvm_cpus = (
        str(cpu) if second_core_cpu is None else f"{cpu},{second_core_cpu}"
    )
    runtime_java = java_identity()
    runtime_host = host_identity(cpu, siblings, allowed, second_core_cpu)

    # Podman's container hostname is not the Linux host identity.
    # The host launcher passes the stable host hostname explicitly.
    if args.host_hostname is not None:
        runtime_host["hostname"] = args.host_hostname

    current_machine_id = machine_id(runtime_host)

    result_key = {
        "language": language,
        "implementation_version": implementation_version,
        "surface": surface,
        "workload": args.workload,
        "stage": args.stage,
        "profile": args.profile,
        "protos_revision": product_before["revision"] if product_before else None,
        "protos_source_state_sha256": (
            product_before["source_state_sha256"] if product_before else None
        ),
        "timing_policy": timing_policy,
        "jfr_policy": jfr_policy,
        "diagnostic_jvm_options": list(args.jvm_option),
        "container_image_id": args.container_image_id,
        "java_identity": runtime_java,
        "host_identity": runtime_host,
    }

    if args.correctness_only:
        result_key["operation"] = "correctness-only"

    if surface in ("canonical", "executable-value"):
        result_key["verification_protocol"] = "polyglot-typed-v1"

    if args.diagnostic:
        result_key["diagnostic_capture"] = "thread-cpu-gc-ctx-v2-dedicated-file"
    if args.diagnostic_jit:
        result_key["diagnostic_jit"] = "jfr-sample-windows-v1"
    if args.diagnostic_affinity:
        result_key["diagnostic_affinity"] = (
            args.diagnostic_affinity + "-linux-thread-v1"
        )

    if language == "ruby":
        prepared_version, prepared_cp = peer_classpath(
            args.version, language="ruby", offline=True
        )
        result_key["ruby_runtime"] = {
            "version": prepared_version,
            "graalvm_version": jvm_runtime.harness_graalvm_version(),
            "artifact_manifest_sha256": sha256_json(
                jvm_runtime.peer_artifact_manifest(prepared_cp)
            ),
        }

    prepare_output(output)
    case = case_id(language, surface, args.workload, args.stage, args.profile)
    if args.correctness_only:
        case += "--correctness"
    if args.diagnostic:
        case += "--diagnostic"
    if args.diagnostic_jit:
        case += "-jit"
    if args.diagnostic_affinity:
        case += "--affinity-" + args.diagnostic_affinity.lower()
    existing = find_existing(output, case, result_key, harness_before)

    emit("PRODUCT_DIRECTORY", product_dir or "-")

    if product_before is not None:
        emit("PROTOS_REVISION", product_before["revision"])
        emit("PROTOS_VERSION", product_before["version"])
        emit("PROTOS_CLEAN", "YES" if product_before["clean"] else "NO")

    emit("LANGUAGE", language)
    emit("IMPLEMENTATION_VERSION", implementation_version)
    emit("SURFACE", surface)
    emit("WORKLOAD", args.workload)
    emit("STAGE", args.stage)
    emit("PROFILE", args.profile)
    if not args.correctness_only:
        emit("MACHINE_ID", current_machine_id)
    emit("HARNESS_GIT_HEAD", harness_before["git_head"])
    emit("HARNESS_DIRTY", "YES" if harness_before["dirty"] else "NO")

    if existing is not None and not args.remeasure:
        emit("RESULT_ALREADY_EXISTS", "YES")

        if not args.correctness_only:
            existing_summary = json.loads(
                (existing / "summary.json").read_text(encoding="utf-8")
            )
            emit_temperature(
                existing_summary["timing"], args.temperature
            )

        emit("RESULT", existing)
        return EXIT_OK

    emit("RESULT_ALREADY_EXISTS", "YES (remeasuring)" if existing else "NO")

    started = utc_now()
    run_id = started.strftime("%Y%m%dT%H%M%S%fZ")
    staging = output / STAGING / f"{case}--{run_id}"
    staging.mkdir(parents=True)
    raw = staging / "raw"
    raw.mkdir()
    jit_jfr = raw / "jit-timeline.jfr" if args.diagnostic_jit else None
    diagnostic_samples = (
        raw / "diagnostic-samples.log" if args.diagnostic else None
    )

    metadata: dict[str, object] = {
        "schema_version": SCHEMA_VERSION,
        "measurement_valid": False,
        "measurement_timestamp": started.isoformat(),
        "run_id": run_id,
        "case": case,
        "result_key": result_key,
        "product_directory": str(product_dir) if product_dir else None,
        "product_before": product_before,
        "protos_revision": result_key["protos_revision"],
        "protos_version": product_before["version"] if product_before else None,
        "protos_clean": product_before["clean"] if product_before else None,
        "language": language,
        "implementation_version": implementation_version,
        "surface": surface,
        "surface_timed_call": surface_def["timed_call"],
        "workload": args.workload,
        "workload_source": producer_name(workload_source),
        "expected_result": expected,
        "stage": args.stage,
        "profile": args.profile,
        "timing_policy": timing_policy,
        "jfr_policy": jfr_policy,
        "harness": harness_before,
        "harness_git_head": harness_before["git_head"],
        "harness_dirty": harness_before["dirty"],
        "java": runtime_java,
        "host": runtime_host,
    }
    summary: dict[str, object] = {"case": case, "expected_result": expected}

    if not args.correctness_only:
        metadata["machine_id"] = current_machine_id
        summary["machine_id"] = current_machine_id

    if args.diagnostic_affinity:
        initial_cpus = (
            [0, 1] if args.diagnostic_affinity == "C" else [0]
        )
        metadata["diagnostic_affinity"] = {
            "profile": args.diagnostic_affinity,
            "initial_jvm_cpus": initial_cpus,
            "measured_thread_cpu": 0,
            "verification": "linux-per-thread-before-and-after",
            "status": "PENDING",
        }
        metadata["host"]["affinity_policy"] = (
            "taskset -c "
            + ",".join(str(cpu) for cpu in initial_cpus)
            + "; pin measured Linux TID to CPU 0"
        )

    try:
        metadata["reference_eligible"] = (
            args.stage == "reference"
            and timing_policy["source"] == "case-policy"
            and not args.jvm_option
            and not args.diagnostic
            and (product_before is None or bool(product_before["clean"]))
        )

        runtime = prepare_surface_runtime(
            cases, surface, surface_def, language, product_dir,
            product_before, metadata, raw,
            args.version if language in PEER_LANGUAGES else None,
        )

        if language in PEER_LANGUAGES:
            actual_peer_version = metadata["peer_runtime"]["implementation_version"]
            if actual_peer_version != implementation_version:
                raise InvalidMeasurement(
                    "PEER_VERSION_MISMATCH",
                    f"{actual_peer_version!r} != {implementation_version!r}",
                )

        runtime_cp = runtime["runtime_cp"]
        main_class = runtime["main_class"]
        system_properties = runtime["system_properties"]
        core_arg = runtime["core_arg"]
        classes = runtime["classes"]

        # 1. Correctness, before any timing.
        code, out = run_logged(
            java_command(
                runtime_cp,
                main_class,
                system_properties,
                [],
                ["correctness", core_arg, str(workload_source)],
                None,
            ),
            raw / "correctness.log",
        )
        actual = output_result(out) if code == 0 else None
        correctness = "PASS" if actual == expected else "FAIL"
        metadata["correctness"] = {"result": correctness, "actual": actual, "exit_code": code}
        emit("CORRECTNESS", correctness)

        if correctness != "PASS":
            raise InvalidMeasurement(
                "CORRECTNESS_FAILED", f"expected {expected}, got {actual!r}"
            )

        if args.correctness_only:
            metadata["measurement_kind"] = "correctness-only"
            metadata["reference_eligible"] = False
            metadata["timing_performed"] = False
            summary["correctness"] = metadata["correctness"]

            if product_dir is not None:
                product_after = product_identity(product_dir)
                metadata["product_after"] = product_after
                changed = compare_product(product_before, product_after)

                if language == "protos":
                    classes_after = jvm_runtime.sha256_tree(classes)
                    if classes_after != metadata["product_classes_sha256"]:
                        changed.append("product_classes_sha256")

                if changed:
                    raise InvalidMeasurement(
                        "PRODUCT_CHANGED_DURING_CORRECTNESS",
                        ",".join(changed),
                    )

            harness_after = producer_hashes(files)
            metadata["harness_after_source_sha256"] = harness_after

            if harness_after != harness_before["source_sha256"]:
                raise InvalidMeasurement(
                    "HARNESS_CHANGED_DURING_CORRECTNESS"
                )

            metadata["measurement_finished"] = utc_now().isoformat()
            metadata["measurement_valid"] = True
            summary["measurement_valid"] = True

            write_json(staging / "summary.json", summary)
            write_json(staging / "metadata.json", metadata)

            final = promote(staging, output / case / run_id)
            emit("TIMING_PERFORMED", "NO")
            emit("MEASUREMENT_VALID", "YES")
            emit("REFERENCE_ELIGIBLE", "NO")
            emit("RESULT", final)
            return EXIT_OK

        # 2. Timing. Explicit diagnostics use a separate result identity.
        load_start = host_load_start()
        timing_jvm_options = list(args.jvm_option)
        if args.diagnostic:
            timing_jvm_options.extend([
                "-Dprotos.benchmarks.measure.diagnostic=true",
                "-Dprotos.benchmarks.measure.samplesFile="
                + str(diagnostic_samples),
            ])

        if args.diagnostic_affinity:
            timing_jvm_options.append(
                "-Dprotos.benchmarks.measure.affinityProfile="
                + args.diagnostic_affinity
            )

        if args.diagnostic_jit:
            timing_jvm_options.extend([
                "-Dpolyglot.engine.BackgroundCompilation=false",
                "-Dpolyglot.engine.TraceCompilation=true",
                "-XX:+PrintCompilation",
                "-Xlog:gc=info,safepoint=info",
                "-Dprotos.benchmarks.measure.jitJfr=" + str(jit_jfr),
            ])

        timing_cpu = (
            "0,1" if args.diagnostic_affinity == "C" else jvm_cpus
        )

        code, out = run_logged(
            java_command(
                runtime_cp,
                main_class,
                system_properties,
                timing_jvm_options,
                [
                    "measure",
                    core_arg,
                    str(workload_source),
                    str(timing_policy["warmup_iterations"]),
                    str(timing_policy["steady_iterations"]),
                    str(timing_policy["sample_calls"]),
                    "-",
                ],
                timing_cpu,
            ),
            raw / "timing.log",
        )
        if code != 0:
            parsed = None
        elif args.diagnostic:
            if (
                diagnostic_samples is None
                or not diagnostic_samples.is_file()
                or diagnostic_samples.stat().st_size == 0
            ):
                raise InvalidMeasurement(
                    "DIAGNOSTIC_SAMPLES_MISSING",
                    "dedicated diagnostic samples file absent or empty",
                )

            try:
                samples_text = diagnostic_samples.read_text(
                    encoding="utf-8"
                )
            except (OSError, UnicodeError) as exc:
                raise InvalidMeasurement(
                    "DIAGNOSTIC_SAMPLES_INVALID", str(exc)
                ) from exc

            parsed = jvm_matrix.parse_output(samples_text)
        else:
            parsed = jvm_matrix.parse_output(out)

        if parsed is None or parsed["result"] != expected:
            raise InvalidMeasurement("TIMING_RUN_FAILED", str(raw / "timing.log"))

        if args.diagnostic_jit:
            if (
                "diagnostic_jfr_scope=all-samples" not in out
                or jit_jfr is None
                or not jit_jfr.is_file()
                or jit_jfr.stat().st_size == 0
            ):
                raise InvalidMeasurement(
                    "DIAGNOSTIC_JIT_JFR_MISSING"
                )

        if args.diagnostic_affinity:
            profile = args.diagnostic_affinity
            initial = "0-1" if profile == "C" else "0"

            markers = (
                f"AFFINITY_PROFILE={profile}",
                f"AFFINITY_INITIAL_MAIN={initial}",
                "MEASURE_THREAD_AFFINITY=0",
                "AFFINITY_SNAPSHOT phase=before aux=",
                "AFFINITY_SNAPSHOT phase=after aux=",
            )

            if not all(
                any(line.startswith(marker) for line in out.splitlines())
                for marker in markers
            ):
                raise InvalidMeasurement(
                    "DIAGNOSTIC_AFFINITY_INVALID",
                    "missing or inconsistent thread-affinity proof",
                )

            metadata["diagnostic_affinity"]["status"] = "VERIFIED"

        timing = timing_summary(parsed)

        if args.diagnostic and "diagnostic_mode=ENABLED" not in out:
            raise InvalidMeasurement("DIAGNOSTIC_CAPTURE_MISSING")

        # A reference selects the lowest observed steady sample. No
        # convergence, dispersion or extreme-sample admission is required.
        # All original samples remain in the retained summary and raw log.
        selected_min = timing["steady_min_ns"]
        timing["selection"] = {
            "method": "minimum-observed-steady-v1",
            "phase": "steady",
            "sample_index": timing["steady_ns"].index(selected_min) + 1,
            "elapsed_ns": selected_min,
            "sample_calls": timing["sample_calls"],
            "ns_per_call": timing["steady_amortized_min_ns_per_call"],
            "convergence_required": False,
        }
        timing["fork_index"] = 1
        fork_timings = [timing]

        # Further independent timing processes, after the single
        # correctness check. Profiles and diagnostics always use one.
        for fork in range(2, timing_policy["forks"] + 1):
            fork_log = raw / f"timing-fork-{fork}.log"
            code, out = run_logged(
                java_command(
                    runtime_cp,
                    main_class,
                    system_properties,
                    timing_jvm_options,
                    [
                        "measure",
                        core_arg,
                        str(workload_source),
                        str(timing_policy["warmup_iterations"]),
                        str(timing_policy["steady_iterations"]),
                        str(timing_policy["sample_calls"]),
                        "-",
                    ],
                    timing_cpu,
                ),
                fork_log,
            )
            parsed = jvm_matrix.parse_output(out) if code == 0 else None

            if parsed is None or parsed["result"] != expected:
                raise InvalidMeasurement("TIMING_RUN_FAILED", str(fork_log))

            fork_timing = timing_summary(parsed)
            fork_min = fork_timing["steady_min_ns"]
            fork_timing["selection"] = {
                **timing["selection"],
                "sample_index": fork_timing["steady_ns"].index(fork_min) + 1,
                "elapsed_ns": fork_min,
                "sample_calls": fork_timing["sample_calls"],
                "ns_per_call": fork_timing["steady_amortized_min_ns_per_call"],
            }
            fork_timing["fork_index"] = fork
            fork_timings.append(fork_timing)

        if len(fork_timings) > 1:
            minima = [
                item["steady_amortized_min_ns_per_call"]
                for item in fork_timings
            ]
            colds = [item["cold_ns"] for item in fork_timings]
            selected_min = statistics.median_low(minima)
            timing = fork_timings[minima.index(selected_min)]
            summary["forks"] = {
                "count": len(fork_timings),
                "selection": "lower-median-fork-minimum-v1",
                "selected_fork_index": timing["fork_index"],
                "steady_min_ns_per_call": minima,
                "steady_min_spread_ratio": (
                    max(minima) / min(minima) if min(minima) > 0 else None
                ),
                "cold_ns": colds,
                "cold_median_ns": statistics.median(colds),
                "processes": fork_timings,
            }
            emit("FORKS", len(fork_timings))
            emit(
                "FORK_STEADY_MIN_NS_PER_CALL",
                ",".join(f"{value:.3f}" for value in minima),
            )

        summary["timing"] = timing

        # Other host processes competing for CPU during timing (builds,
        # tests, other agents) change the measured speed of identical code.
        host_load = host_load_finish(load_start)
        metadata["host_load"] = host_load
        summary["host_load_status"] = host_load["status"]

        if host_load["status"] != "IDLE":
            metadata["reference_eligible"] = False

        emit("HOST_LOAD", host_load["status"])
        if "foreign_cpus" in host_load:
            emit("HOST_FOREIGN_CPUS", f"{host_load['foreign_cpus']:.3f}")

        emit(
            "STEADY_MIN_NS_PER_CALL",
            f"{timing['steady_amortized_min_ns_per_call']:.9f}",
        )
        emit("CONVERGENCE_REQUIRED", "NO")

        # 3. Optional profile: same checkout, adapter, workload and case.
        if jfr_policy is not None:
            jfr_dir = staging / "jfr"
            jfr_dir.mkdir()
            recording = jfr_dir / "steady.jfr"
            jfr_options = list(cases.get("jfr_jvm_options", []))
            code, out = run_logged(
                java_command(
                    runtime_cp,
                    main_class,
                    system_properties,
                    jfr_options,
                    [
                        "measure",
                        core_arg,
                        str(workload_source),
                        str(jfr_policy["warmup_iterations"]),
                        str(jfr_policy["steady_iterations"]),
                        str(jfr_policy["sample_calls"]),
                        str(recording),
                    ],
                    jvm_cpus,
                ),
                raw / "jfr.log",
            )

            if (
                code != 0
                or output_result(out) != expected
                or "jfr_scope=steady" not in out
                or not recording.is_file()
            ):
                raise InvalidMeasurement("JFR_RUN_FAILED", str(raw / "jfr.log"))

            summary["jfr"] = {
                "file": str(recording.relative_to(staging)),
                "sha256": sha256_file(recording),
                "scope": "steady",
                "boundary": "engine starts jdk.jfr.Recording before the first "
                "steady iteration and stops it after the last",
                "jvm_options": jfr_options,
                "policy": jfr_policy,
                "timing_is_separate_run": True,
            }
            emit("JFR", "RECORDED")

        # 4. Identity after the complete batch.
        if product_dir is not None:
            product_after = product_identity(product_dir)
            metadata["product_after"] = product_after
            changed = compare_product(product_before, product_after)

            if language == "protos":
                classes_after = jvm_runtime.sha256_tree(classes)

                if classes_after != metadata["product_classes_sha256"]:
                    changed.append("product_classes_sha256")

            if changed:
                raise InvalidMeasurement(
                    "PRODUCT_CHANGED_DURING_MEASUREMENT", ",".join(changed)
                )

        harness_after = producer_hashes(files)
        metadata["harness_after_source_sha256"] = harness_after

        if harness_after != harness_before["source_sha256"]:
            changed = sorted(
                name
                for name in set(harness_after) | set(harness_before["source_sha256"])
                if harness_after.get(name) != harness_before["source_sha256"].get(name)
            )
            raise InvalidMeasurement(
                "HARNESS_CHANGED_DURING_MEASUREMENT", ",".join(changed)
            )

        finished = utc_now()
        metadata["measurement_finished"] = finished.isoformat()
        metadata["measurement_valid"] = True
        summary["measurement_valid"] = True
        if args.diagnostic:
            metadata["diagnostic_capture"] = (
                "thread-cpu-gc-ctx-v2-dedicated-file"
            )
            metadata["diagnostic_samples"] = {
                "file": "raw/diagnostic-samples.log",
                "sha256": sha256_file(diagnostic_samples),
                "separate_from_jvm_stdout": True,
            }
            summary["diagnostic"] = {
                "classification": "DIAGNOSTIC_ONLY",
                "report": "diagnostic.json",
                "samples_file": "raw/diagnostic-samples.log",
            }

        if args.diagnostic_jit:
            jit_evidence = {
                "classification": "DIAGNOSTIC_ONLY",
                "file": "raw/jit-timeline.jfr",
                "sha256": sha256_file(jit_jfr),
                "scope": "cold-warmup-steady",
                "sample_event": "protos.benchmarks.SampleWindow",
                "jvm_options": timing_jvm_options,
                "event_correlation": "PENDING_JFR_VALIDATION",
                "jit_maturity": "NOT_PROVEN",
            }
            metadata["diagnostic_jit"] = jit_evidence
            summary["diagnostic"]["jit"] = jit_evidence

        write_json(staging / "summary.json", summary)
        write_json(staging / "metadata.json", metadata)

        if args.diagnostic_jit:
            import jit_timeline

            try:
                timeline = jit_timeline.analyze_jfr(
                    jit_jfr,
                    {
                        "cold": 1,
                        "warmup": timing_policy["warmup_iterations"],
                        "steady": timing_policy["steady_iterations"],
                    },
                    timing_policy["sample_calls"],
                )
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                raise InvalidMeasurement(
                    "DIAGNOSTIC_JIT_TIMELINE_INVALID", str(exc)
                ) from exc

            timeline_path = staging / "jit-timeline.json"
            write_json(timeline_path, timeline)

            evidence = metadata["diagnostic_jit"]
            evidence["timeline_file"] = "jit-timeline.json"
            evidence["timeline_sha256"] = sha256_file(timeline_path)
            evidence["event_correlation"] = "TEMPORAL_OVERLAP_ONLY"

            write_json(staging / "summary.json", summary)
            write_json(staging / "metadata.json", metadata)

        if args.diagnostic:
            import measure_diagnostics

            try:
                report = measure_diagnostics.analyze(
                    diagnostic_samples, expected
                )
            except (ValueError, OSError) as exc:
                raise InvalidMeasurement(
                    "DIAGNOSTIC_ANALYSIS_FAILED", str(exc)
                ) from exc

            if (
                not report["correctness"]["prior_gate_verified"]
                or not all(
                    report["phases"][phase]["thread_cpu_complete"]
                    and report["phases"][phase]["context_switches_complete"]
                    and report["phases"][phase]["gc_samples_complete"]
                    for phase in ("cold", "warmup", "steady")
                )
            ):
                raise InvalidMeasurement(
                    "DIAGNOSTIC_CAPTURE_INCOMPLETE"
                )

            report["source"]["path"] = str(
                (
                    output / case / run_id / "raw"
                    / "diagnostic-samples.log"
                ).resolve()
            )
            if args.diagnostic_jit:
                report["jit_capture"] = metadata["diagnostic_jit"]
            if args.diagnostic_affinity:
                report["affinity"] = metadata["diagnostic_affinity"]
            write_json(staging / "diagnostic.json", report)

        final = promote(staging, output / case / run_id)
        emit("MEASUREMENT_VALID", "YES")
        if args.diagnostic:
            emit("DIAGNOSTIC_REPORT", final / "diagnostic.json")
            emit("REFERENCE_ELIGIBLE", "NO")
        if args.diagnostic_jit:
            emit("DIAGNOSTIC_JFR", final / "raw" / "jit-timeline.jfr")
            emit("JIT_TIMELINE", final / "jit-timeline.json")
        emit_temperature(timing, args.temperature)
        emit("RESULT", final)
        return EXIT_OK

    except (InvalidMeasurement, SurfaceUnsupported) as exc:
        if isinstance(exc, SurfaceUnsupported):
            reason, detail = "SURFACE_UNSUPPORTED", exc.reason
        else:
            reason, detail = exc.reason, exc.detail

        metadata["measurement_valid"] = False
        metadata["invalid_reason"] = reason
        metadata["invalid_detail"] = detail
        summary["measurement_valid"] = False
        summary["invalid_reason"] = reason
        write_json(staging / "summary.json", summary)
        write_json(staging / "metadata.json", metadata)
        final = promote(staging, output / case / f"{run_id}.invalid")
        emit("MEASUREMENT_VALID", "NO")
        emit("REASON", reason)

        if detail:
            emit("DETAIL", detail)

        emit("INVALID_RECORD", final)

        if isinstance(exc, SurfaceUnsupported):
            raise

        return EXIT_INVALID


if __name__ == "__main__":
    sys.exit(main())
