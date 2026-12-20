#!/usr/bin/env python3
# THE LICENSED WORK IS PROVIDED UNDER THE TERMS OF THE ADAPTIVE PUBLIC LICENSE
# ("LICENSE") AS FIRST COMPLETED BY: Guillermo Adrián Molina.
# See LICENSE.TXT at the repository root.

"""Single host entry point for the four-language GraalVM harness."""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

from harness import workload_catalog

ROOT = Path(__file__).resolve().parent
HARNESS_DIR = ROOT / "harness"
RESULTS = ROOT / "results"
CONTAINER_ROOT = "/workspaces/protos-benchmarks"
CONTAINER_PRODUCT = "/workspaces/protos"

LANGUAGES = workload_catalog.LANGUAGES
DEFAULT_PROTOS_IMAGE = "localhost/protos-bench-runner:protos-graal25.6.5.1-standalone"
DEFAULT_RUBY_IMAGE = "localhost/protos-bench-runner:ruby-40.1.1-graal25.6.5.1"
DEFAULT_IMAGE = (
    "localhost/protos-bench-runner:"
    "graal25.6.5.1-standalone"
)

COMMANDS = (
    "validate",
    "correctness",
    "measure",
    "smoke",
    "graphs-capture",
    "graphs-analyze",
    "graphs-summarize",
    "graphs-verify",
    "cold-capture",
    "bytecode-capture",
    "cold-analyze",
    "cold-summarize",
    "structural-report",
    "image-status",
    "image-build",
    "peer-prepare",
    "product-prepare",
    "bytecode-prepare",
)


class HarnessError(Exception):
    pass


def load_catalog():
    try:
        cases = workload_catalog.catalog()
    except RuntimeError as error:
        raise HarnessError(str(error)) from error

    return {
        "schema": 1,
        "workloads": [
            {
                "id": name,
                "expected": case["expected"],
                "jvm_sample_calls": case["jvm_sample_calls"],
                "sources": {
                    language: str(path.relative_to(
                        workload_catalog.CASES_ROOT.resolve()
                    ))
                    for language, path in case["sources"].items()
                },
            }
            for name, case in cases.items()
        ],
    }



def validate():
    data = load_catalog()

    cases = json.loads(
        (HARNESS_DIR / "policy" / "cases.json").read_text(
            encoding="utf-8"
        )
    )
    graphs = json.loads(
        (HARNESS_DIR / "policy" / "graphs.json").read_text(
            encoding="utf-8"
        )
    )

    if cases.get("schema") != 1 or graphs.get("schema") != 1:
        raise HarnessError("Invalid measurement policy schema")

    ids = {item["id"] for item in data["workloads"]}

    policy = cases["policy"]
    for stage in ("smoke", "reference"):
        for kind in ("timing", "jfr"):
            values = policy["default"][stage][kind]
            for key in ("warmup_iterations", "steady_iterations"):
                if not isinstance(values.get(key), int):
                    raise HarnessError(
                        f"Invalid {stage}/{kind}/{key}"
                    )
            forks = values.get("forks", 1)
            if (
                not isinstance(forks, int)
                or isinstance(forks, bool)
                or forks < 1
            ):
                raise HarnessError(f"Invalid {stage}/{kind}/forks")

    for identifier in policy.get("workloads", {}):
        if identifier not in ids:
            raise HarnessError(
                f"Unknown policy workload: {identifier}"
            )

    for ladder in graphs.get("ladders", {}).values():
        for rung in ladder:
            if rung["workload"] not in ids:
                raise HarnessError(
                    f"Unknown graph workload: {rung['workload']}"
                )

    print(f"CATALOG_VALID=YES")
    print(f"WORKLOADS={len(ids)}")
    print("LANGUAGES=protos,js,python,ruby")
    print("MEASUREMENT_POLICY=VALID")
    print("GRAPH_POLICY=VALID")


def selected_cases(selector):
    try:
        return list(
            workload_catalog.select_workloads(selector)
        )
    except (RuntimeError, ValueError) as error:
        raise HarnessError(str(error)) from error



def selected_languages(selector):
    if selector == "all":
        return LANGUAGES
    if selector not in LANGUAGES:
        raise HarnessError(f"Unknown language: {selector}")
    return (selector,)


def output_path(requested, category):
    if requested:
        candidate = Path(requested)
        path = (candidate if candidate.is_absolute()
                else ROOT / candidate).resolve()
    else:
        path = (RESULTS / "local" / "harness" / category).resolve()

    if not path.is_relative_to(RESULTS.resolve()):
        raise HarnessError(
            "Output must be inside the repository results directory"
        )

    return path


def container_output(path):
    return f"{CONTAINER_ROOT}/{path.relative_to(ROOT)}"


def runtime_image(args, language):
    """Select the language-specific pinned GraalVM runtime."""
    if language == "protos":
        return args.protos_image
    if language == "ruby":
        return args.ruby_image
    return args.image


def selected_runtime_images(args):
    """Unique runtime images and their actual build recipes."""
    selected = {}

    for language in selected_languages(args.language):
        image = runtime_image(args, language)

        containerfile = {
            "protos": "Containerfile.protos",
            "ruby": "Containerfile.ruby",
        }.get(language, "Containerfile")

        previous = selected.setdefault(image, containerfile)

        if previous != containerfile:
            raise HarnessError(
                f"Conflicting runtime recipes for image: {image}"
            )

    return tuple(selected.items())


def podman_binary():
    binary = os.environ.get("PODMAN", "").strip() or "podman"
    if shutil.which(binary) is None:
        raise HarnessError(
            f"PODMAN_NOT_AVAILABLE: {binary}. "
            "The Linux host needs Podman, not Java or Maven."
        )
    return binary


def image_present(binary, image):
    result = subprocess.run(
        [binary, "image", "inspect", image],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    return result.returncode == 0


def require_image(binary, image):
    if not image_present(binary, image):
        raise HarnessError(
            f"IMAGE_NOT_AVAILABLE: {image}. "
            "The image is not available locally. "
            "Use 'make image-build' only when explicitly authorized. "
            "No automatic build or pull is performed."
        )


def image_identity(binary, image):
    """Resolve the immutable ID of an already-present local image."""
    result = subprocess.run(
        [
            binary, "image", "inspect",
            "--format", "{{.Id}}", image,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )

    raw = result.stdout.strip().removeprefix("sha256:")

    if result.returncode or not re.fullmatch(r"[0-9a-f]{64}", raw):
        raise HarnessError(
            f"IMAGE_ID_UNAVAILABLE: {image}. "
            "Cannot identify the local image; measurement refused."
        )

    return "sha256:" + raw


def product_directory(value):
    path = Path(value).expanduser().resolve()
    if not (path / "pom.xml").is_file():
        raise HarnessError(
            f"Invalid Protos checkout: {path}. "
            "Specify PROTOS_REPO=/path/to/protos."
        )
    return path


def run_container(binary, image, product, arguments, *, allow_network=False):
    require_image(binary, image)

    cache = ROOT / ".work" / "runner-m2"
    cache.mkdir(parents=True, exist_ok=True)

    command = [
        binary,
        "run",
        "--rm",
        "--pull=never",
        *([] if allow_network else ["--network=none"]),
        "--userns=keep-id:uid=1000,gid=1000",
        "--volume",
        f"{ROOT}:{CONTAINER_ROOT}:rw",
        "--volume",
        f"{cache}:/home/vscode/.m2:rw",
    ]

    if product is not None:
        command.extend([
            "--volume",
            f"{product}:{CONTAINER_PRODUCT}:rw",
        ])

    command.extend([
        "--workdir",
        CONTAINER_ROOT,
        "--entrypoint",
        "/usr/bin/python3",
        image,
        *arguments,
    ])

    return subprocess.run(command, cwd=ROOT, check=False).returncode


def run_measurement(args, command):
    if command == "correctness" and args.temperature != "hot":
        raise HarnessError(
            "--temperature is only applicable to timed measurements"
        )

    selector = args.case or (
        "primitive-return-literal" if command == "smoke" else "all"
    )
    workloads = selected_cases(selector)
    languages = selected_languages(args.language)
    output = output_path(
        args.output,
        "correctness" if command == "correctness"
        else "measure",
    )

    binary = podman_binary()

    host_hostname = platform.node().strip()
    if not host_hostname:
        raise HarnessError(
            "HOST_ID_UNAVAILABLE: cannot determine the host hostname"
        )

    product = (
        product_directory(args.product)
        if "protos" in languages else None
    )

    requested_versions = {
        "protos": args.protos_version,
        "js": args.js_version,
        "python": args.python_version,
        "ruby": args.ruby_version,
    }

    for workload in workloads:
        for language in languages:
            selected_image = runtime_image(args, language)
            require_image(binary, selected_image)
            runtime_image_id = image_identity(binary, selected_image)
            arguments = [
                "harness/measure_protos.py",
                "--language", language,
                "--workload", workload,
                "--stage",
                "smoke" if command in ("smoke", "correctness")
                else args.stage,
                "--profile",
                "none" if command in ("smoke", "correctness")
                else args.profile,
                "--output", container_output(output),
                "--container-image-id", runtime_image_id,
                "--host-hostname", host_hostname,
                "--temperature", args.temperature,
            ]

            if language == "protos":
                arguments.extend([
                    "--dir", CONTAINER_PRODUCT,
                    "--surface", args.surface,
                ])

            requested_version = requested_versions[language]
            if requested_version is not None:
                arguments.extend(["--version", requested_version])

            if args.cpu is not None:
                arguments.extend(["--cpu", str(args.cpu)])

            if command == "correctness":
                arguments.append("--correctness-only")

            if command == "measure":
                for option in args.jvm_option:
                    arguments.append(f"--jvm-option={option}")

                if args.forks is not None:
                    arguments.extend(["--forks", str(args.forks)])

                if args.diagnostic:
                    arguments.append("--diagnostic")

                if args.diagnostic_affinity is not None:
                    arguments.extend(
                        ["--diagnostic-affinity", args.diagnostic_affinity]
                    )

            if args.allow_dirty_product:
                arguments.append("--allow-dirty-product")

            if args.remeasure:
                arguments.append("--remeasure")

            code = run_container(
                binary, selected_image, product, arguments
            )
            if code:
                return code

    return 0



def run_bytecode_prepare(args):
    """Explicit online processor preparation in the existing runner.

    The host never invokes Maven. The prepared artifact is retained in
    the runner Maven cache and checked again with network disabled.
    """
    import xml.etree.ElementTree as ET

    if args.language == "ruby":
        print("BYTECODE_DSL=NOT_APPLICABLE")
        print("REASON=AST_RUNTIME_NO_BYTECODE_DSL")
        return 0

    version = args.bytecode_version

    if version is None:
        pom = ET.parse(HARNESS_DIR / "pom.xml").getroot()

        namespace = ""
        if pom.tag.startswith("{"):
            namespace = pom.tag.split("}", 1)[0] + "}"

        properties = pom.find(
            f"{namespace}properties"
        )

        if properties is None:
            raise HarnessError(
                "BYTECODE_GRAALVM_VERSION_UNAVAILABLE"
            )

        version = properties.findtext(
            f"{namespace}graal.languages.version",
            "",
        ).strip()

    if not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}",
        version or "",
    ):
        raise HarnessError(
            f"Invalid bytecode processor version: {version!r}"
        )

    binary = podman_binary()
    selected_image = runtime_image(args, "js")
    require_image(binary, selected_image)

    prepare_arguments = [
        "harness/bytecode_size_runtime.py",
        "prepare",
        "--version",
        version,
    ]

    code = run_container(
        binary,
        selected_image,
        None,
        prepare_arguments,
        allow_network=True,
    )

    if code:
        return code

    check_arguments = [
        "harness/bytecode_size_runtime.py",
        "check",
        "--version",
        version,
    ]

    return run_container(
        binary,
        selected_image,
        None,
        check_arguments,
        allow_network=False,
    )



def run_product_prepare(args):
    """Prepare Protos dependencies outside all measurement JVMs."""
    binary = podman_binary()
    selected_image = runtime_image(args, "protos")
    require_image(binary, selected_image)

    product = product_directory(args.product)

    arguments = [
        "harness/measure_protos.py",
        "--prepare-product",
        "--language", "protos",
        "--dir", CONTAINER_PRODUCT,
    ]

    if args.protos_version is not None:
        arguments.extend([
            "--version", args.protos_version,
        ])

    return run_container(
        binary,
        selected_image,
        product,
        arguments,
        allow_network=True,
    )


def run_peer_prepare(args):
    """Explicit peer preparation; no benchmark execution."""
    if args.language == "protos":
        raise HarnessError(
            "PEER_PREPARE_LANGUAGE: select js, python, ruby or all"
        )

    languages = (
        ("js", "python", "ruby") if args.language == "all"
        else (args.language,)
    )

    binary = podman_binary()

    for language in languages:
        selected_image = runtime_image(args, language)
        require_image(binary, selected_image)
        arguments = [
            "harness/measure_protos.py",
            "--prepare-peer",
            "--language", language,
        ]

        version = {
            "js": args.js_version,
            "python": args.python_version,
            "ruby": args.ruby_version,
        }[language]

        if version:
            arguments.extend(["--version", version])

        code = run_container(
            binary,
            selected_image,
            None,
            arguments,
            allow_network=(language != "ruby"),
        )

        if code:
            return code

    return 0



def run_bytecode(args):
    """Host launcher for the separate Bytecode DSL diagnostic."""
    if not args.case or args.case == "all":
        raise HarnessError("Select exactly one CASE")

    selected_cases(args.case)

    if args.language == "all":
        raise HarnessError("Select exactly one LANGUAGE")

    if not 1 <= args.bytecode_calls <= 1000000:
        raise HarnessError("Invalid BYTECODE_CALLS")

    binary = podman_binary()
    selected_image = runtime_image(args, args.language)
    require_image(binary, selected_image)

    product = (
        product_directory(args.product)
        if args.language == "protos"
        else None
    )

    output = output_path(args.output, "bytecode")

    arguments = [
        "harness/measure_graphs.py",
        "bytecode",
        "--output", container_output(output),
        "--language", args.language,
        "--workload", args.case,
        "--calls", str(args.bytecode_calls),
    ]

    if args.language == "protos":
        arguments.extend(["--dir", CONTAINER_PRODUCT])

    version = {
        "protos": args.protos_version,
        "js": args.js_version,
        "python": args.python_version,
        "ruby": args.ruby_version,
    }[args.language]

    if version is not None:
        arguments.extend(["--version", version])

    if args.cpu is not None:
        arguments.extend(["--cpu", str(args.cpu)])

    return run_container(
        binary, selected_image, product, arguments
    )


def run_cold(args):
    """Host orchestration; Graal JVM execution stays inside Podman."""
    import re

    safe_root = re.sub(
        r"[^A-Za-z0-9_.-]", "_", args.root
    )
    if not safe_root:
        raise HarnessError("Invalid root selector")

    category = f"cold/tier-{args.tier}/{safe_root}"
    output = output_path(args.output, category)

    if args.command == "cold-capture":
        if not args.case or args.case == "all":
            raise HarnessError(
                "Cold capture requires exactly one CASE"
            )
        selected_cases(args.case)

        if args.language == "all":
            raise HarnessError(
                "Cold capture requires exactly one LANGUAGE"
            )

        binary = podman_binary()
        selected_image = runtime_image(args, args.language)
        require_image(binary, selected_image)
        product = (
            product_directory(args.product)
            if args.language != "ruby" else None
        )

        last_threshold = (
            args.last_threshold
            if args.last_threshold is not None
            else (1000000 if args.tier == 1 else 1000)
        )

        arguments = [
            "harness/measure_graphs.py",
            "cold",
            "--output", container_output(output),
            "--language", args.language,
            "--workload", args.case,
            "--tier", str(args.tier),
            "--root", args.root,
            "--warmup-calls", str(args.warmup_calls),
            "--invocations", str(args.invocations),
            "--first-threshold", str(args.first_threshold),
            "--last-threshold", str(last_threshold),
        ]

        if args.language != "ruby":
            arguments.extend(["--dir", CONTAINER_PRODUCT])

        if args.cpu is not None:
            arguments.extend(["--cpu", str(args.cpu)])

        for option in args.jvm_option:
            arguments.append(f"--jvm-option={option}")

        if args.retain_recompiled_tiers:
            arguments.append("--retain-recompiled-tiers")

        selected_version = {
            "protos": args.protos_version,
            "js": args.js_version,
            "python": args.python_version,
            "ruby": args.ruby_version,
        }[args.language]
        if selected_version is not None:
            arguments.extend([
                "--version", selected_version
            ])

        return run_container(
            binary, selected_image, product, arguments
        )

    operation = (
        "analyze"
        if args.command == "cold-analyze"
        else "cold-summarize"
    )

    command = [
        sys.executable,
        str(HARNESS_DIR / "measure_graphs.py"),
        operation,
        "--output", str(output),
    ]

    if operation == "analyze" and args.keep_graphs:
        command.append("--keep-graphs")

    return subprocess.run(
        command,
        cwd=ROOT,
        check=False,
    ).returncode



def run_structural_report(args):
    """Generate a derived report without running a guest JVM."""
    bytecode = output_path(
        args.bytecode_dir, "bytecode"
    )
    tier1 = output_path(
        args.tier1_dir, "cold/tier-1/all"
    )
    tier2 = output_path(
        args.tier2_dir, "cold/tier-2/all"
    )
    destination = output_path(
        args.output, "structural"
    )

    for source in (tier1, tier2, bytecode):
        if (
            destination == source
            or destination.is_relative_to(source)
            or source.is_relative_to(destination)
        ):
            raise HarnessError(
                "Structural report output overlaps capture inputs"
            )

    return subprocess.run(
        [
            sys.executable,
            str(HARNESS_DIR / "measure_graphs.py"),
            "structural-report",
            "--tier1", str(tier1),
            "--tier2", str(tier2),
            "--bytecode", str(bytecode),
            "--output", str(destination),
            "--workload", args.case or "all",
            "--language", args.language,
        ],
        cwd=ROOT,
        check=False,
    ).returncode


def run_graphs(args):
    output = output_path(args.output, "graphs")

    if args.command == "graphs-capture":
        load_catalog()
        selector = args.case or "ladder"

        if selector not in ("ladder", "all"):
            selected_cases(selector)

        binary = podman_binary()
        product = (
            product_directory(args.product)
            if any(lang != "ruby" for lang in selected_languages(args.language)) else None
        )

        for language in selected_languages(args.language):
            selected_image = runtime_image(args, language)
            require_image(binary, selected_image)
            arguments = [
                "harness/measure_graphs.py",
                "capture",
                "--output", container_output(output),
                "--language", language,
                "--workload", selector,
                "--stage", args.stage,
            ]
            if language != "ruby":
                arguments.extend(["--dir", CONTAINER_PRODUCT])
            if args.cpu is not None:
                arguments.extend(["--cpu", str(args.cpu)])
            if args.remeasure:
                arguments.append("--remeasure")
            if language == "ruby" and args.ruby_version is not None:
                arguments.extend(["--ruby-version", args.ruby_version])
            code = run_container(
                binary, selected_image,
                product if language != "ruby" else None,
                arguments,
            )
            if code:
                return code
        return 0

    action = args.command.removeprefix("graphs-")

    command = [
        sys.executable,
        str(HARNESS_DIR / "measure_graphs.py"),
        action,
        "--output",
        str(output),
    ]

    if action == "analyze" and args.keep_graphs:
        command.append("--keep-graphs")

    return subprocess.run(
        command, cwd=ROOT, check=False
    ).returncode


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Protos/GraalJS/GraalPy/TruffleRuby Podman benchmark harness"
    )
    parser.add_argument("command", choices=COMMANDS)
    parser.add_argument("--case")
    parser.add_argument(
        "--language", choices=(*LANGUAGES, "all"), default="all"
    )
    parser.add_argument(
        "--stage", choices=("smoke", "reference"),
        default="reference",
    )
    parser.add_argument(
        "--profile", choices=("none", "jfr"),
        default="none",
    )
    parser.add_argument("--surface", default="canonical")
    parser.add_argument(
        "--temperature",
        choices=("cold", "hot", "both"),
        default="hot",
        help="cold: first guest call; hot: warmed steady samples; "
        "both: report both observations from the same run",
    )
    parser.add_argument("--bytecode-version")
    parser.add_argument("--protos-version")
    parser.add_argument("--js-version")
    parser.add_argument("--python-version")
    parser.add_argument("--ruby-version")
    parser.add_argument("--cpu", type=int)
    parser.add_argument("--output")
    parser.add_argument("--remeasure", action="store_true")
    parser.add_argument("--keep-graphs", action="store_true")
    parser.add_argument(
        "--product",
        default=str(ROOT.parent / "protos"),
    )
    parser.add_argument("--bytecode-dir")
    parser.add_argument("--tier1-dir")
    parser.add_argument("--tier2-dir")
    parser.add_argument("--tier", type=int, choices=(1, 2), default=2)
    parser.add_argument("--root", default="primary")
    parser.add_argument(
        "--retain-recompiled-tiers",
        action="store_true",
    )
    parser.add_argument("--warmup-calls", type=int, default=0)
    parser.add_argument("--invocations", type=int, default=2000)
    parser.add_argument("--bytecode-calls", type=int, default=100)
    parser.add_argument("--first-threshold", type=int, default=100)
    parser.add_argument("--last-threshold", type=int)
    parser.add_argument("--jvm-option", action="append", default=[])
    parser.add_argument("--forks", type=int)
    parser.add_argument(
        "--diagnostic",
        action="store_true",
        help="diagnostic timing capture (never reference-eligible)",
    )
    parser.add_argument(
        "--diagnostic-affinity",
        choices=("A", "C"),
        help="with --diagnostic: A all JVM threads on CPU0; C JVM on CPUs "
        "0,1 with the measured thread pinned to CPU0",
    )
    parser.add_argument(
        "--allow-dirty-product",
        action="store_true",
        help="measure an uncommitted Protos checkout (diagnostic; never "
        "reference-eligible)",
    )
    parser.add_argument("--image", default=DEFAULT_IMAGE)
    parser.add_argument("--protos-image", default=DEFAULT_PROTOS_IMAGE)
    parser.add_argument("--ruby-image", default=DEFAULT_RUBY_IMAGE)
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    try:
        if args.command == "validate":
            validate()
            return 0

        if args.command == "image-status":
            binary = podman_binary()
            missing = False

            for image, _ in selected_runtime_images(args):
                available = image_present(binary, image)

                print(
                    "IMAGE_AVAILABLE="
                    + ("YES" if available else "NO")
                )
                print(f"IMAGE={image}")

                missing |= not available

            if missing:
                print(
                    "Build explicitly with make image-build "
                    "when authorized."
                )

            return 3 if missing else 0

        if args.command == "image-build":
            binary = podman_binary()

            for image, containerfile in selected_runtime_images(args):
                code = subprocess.run(
                    [
                        binary, "build",
                        "--pull=missing",
                        "--file", str(HARNESS_DIR / containerfile),
                        "--tag", image,
                        str(HARNESS_DIR),
                    ],
                    cwd=ROOT,
                    check=False,
                ).returncode

                if code:
                    return code

            return 0

        if args.command == "peer-prepare":
            return run_peer_prepare(args)

        if args.command == "product-prepare":
            return run_product_prepare(args)

        if args.command == "bytecode-prepare":
            return run_bytecode_prepare(args)

        if args.command == "structural-report":
            return run_structural_report(args)

        if args.command in ("correctness", "measure", "smoke"):
            return run_measurement(args, args.command)

        if args.command == "bytecode-capture":
            return run_bytecode(args)

        if args.command.startswith("cold-"):
            return run_cold(args)

        return run_graphs(args)

    except (HarnessError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
