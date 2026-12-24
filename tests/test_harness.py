# THE LICENSED WORK IS PROVIDED UNDER THE TERMS OF THE ADAPTIVE PUBLIC LICENSE
# ("LICENSE") AS FIRST COMPLETED BY: Guillermo Adrián Molina.
# See LICENSE.TXT at the repository root.

"""Host harness contracts; no container or JVM execution."""

import contextlib
import io
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import benchmark as h


class CatalogTest(unittest.TestCase):
    def test_catalog_is_complete(self):
        data = h.load_catalog()
        self.assertEqual(len(data["workloads"]), 31)

        for item in data["workloads"]:
            self.assertEqual(
                set(item["sources"]),
                {"protos", "js", "python", "ruby"},
            )

    def test_validate_is_static(self):
        output = io.StringIO()

        with contextlib.redirect_stdout(output):
            h.validate()

        self.assertIn("CATALOG_VALID=YES", output.getvalue())
        self.assertIn("MEASUREMENT_POLICY=VALID", output.getvalue())
        self.assertIn("GRAPH_POLICY=VALID", output.getvalue())

    def test_language_and_workload_selection(self):
        self.assertEqual(
            h.selected_languages("all"),
            ("protos", "js", "python", "ruby"),
        )
        self.assertEqual(
            h.selected_languages("js"),
            ("js",),
        )
        self.assertEqual(
            h.selected_languages("ruby"),
            ("ruby",),
        )
        self.assertEqual(
            h.selected_cases("factorial"),
            ["factorial"],
        )

        with self.assertRaises(h.HarnessError):
            h.selected_cases("nonexistent")

        with self.assertRaises(h.HarnessError):
            h.selected_languages("java")


class PodmanContractTest(unittest.TestCase):
    def test_missing_image_fails_without_build_or_pull(self):
        result = subprocess.CompletedProcess(
            ["podman", "image", "inspect"],
            1, "", "image not known",
        )

        with mock.patch.object(
            h.subprocess, "run", return_value=result
        ) as run:
            with self.assertRaisesRegex(
                h.HarnessError, "IMAGE_NOT_AVAILABLE"
            ):
                h.require_image("podman", h.DEFAULT_IMAGE)

        command = run.call_args.args[0]
        self.assertEqual(command[:3], [
            "podman", "image", "inspect"
        ])
        self.assertNotIn("build", command)
        self.assertNotIn("pull", command)

    def test_image_identity_reads_immutable_local_id(self):
        identifier = "sha256:" + "a" * 64
        result = subprocess.CompletedProcess(
            [], 0, identifier + "\n", "",
        )

        with mock.patch.object(
            h.subprocess, "run", return_value=result
        ) as run:
            self.assertEqual(
                h.image_identity("podman", h.DEFAULT_IMAGE),
                identifier,
            )

        command = run.call_args.args[0]
        self.assertEqual(
            command[:3], ["podman", "image", "inspect"]
        )
        self.assertIn("--format", command)
        self.assertNotIn("pull", command)
        self.assertNotIn("build", command)

    def test_image_identity_rejects_unresolved_image(self):
        result = subprocess.CompletedProcess(
            [], 1, "", "image not found",
        )

        with mock.patch.object(
            h.subprocess, "run", return_value=result
        ):
            with self.assertRaisesRegex(
                h.HarnessError, "IMAGE_ID_UNAVAILABLE"
            ):
                h.image_identity("podman", h.DEFAULT_IMAGE)

    def test_container_uses_offline_podman(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_root = pathlib.Path(tmp)
            result = subprocess.CompletedProcess([], 0)

            with (
                mock.patch.object(h, "ROOT", fake_root),
                mock.patch.object(h, "require_image"),
                mock.patch.object(
                    h.subprocess, "run", return_value=result
                ) as run,
            ):
                code = h.run_container(
                    "podman",
                    h.DEFAULT_IMAGE,
                    None,
                    ["harness/measure_protos.py", "--help"],
                )

            self.assertEqual(code, 0)

            command = run.call_args.args[0]
            self.assertEqual(command[:2], ["podman", "run"])
            self.assertIn("--pull=never", command)
            self.assertIn("--network=none", command)
            self.assertIn("--userns=keep-id:uid=1000,gid=1000", command)
            self.assertIn("--entrypoint", command)
            self.assertIn("/usr/bin/python3", command)
            self.assertNotIn("java", command)
            self.assertNotIn("mvn", command)

    def test_correctness_routes_to_existing_engine(self):
        args = h.parse_args([
            "correctness",
            "--case", "factorial",
            "--language", "js",
        ])

        with (
            mock.patch.object(
                h, "podman_binary", return_value="podman"
            ),
            mock.patch.object(h, "require_image"),
            mock.patch.object(
                h, "image_identity",
                return_value="sha256:" + "a" * 64,
            ),
            mock.patch.object(
                h, "run_container", return_value=0
            ) as run,
        ):
            code = h.run_measurement(args, "correctness")

        self.assertEqual(code, 0)
        self.assertEqual(run.call_count, 1)

        command = run.call_args.args[3]
        self.assertIn("--correctness-only", command)
        self.assertIn("--workload", command)
        self.assertIn("factorial", command)
        self.assertIn("smoke", command)
        self.assertIn("js", command)
        self.assertIn("--container-image-id", command)
        self.assertIn("sha256:" + "a" * 64, command)

    def test_host_hostname_is_forwarded_to_measurement(self):
        args = h.parse_args([
            "measure",
            "--case", "factorial",
            "--language", "js",
        ])

        with (
            mock.patch.object(
                h, "podman_binary", return_value="podman"
            ),
            mock.patch.object(h, "require_image"),
            mock.patch.object(
                h, "image_identity",
                return_value="sha256:" + "a" * 64,
            ),
            mock.patch.object(
                h.platform, "node", return_value="home-workstation"
            ),
            mock.patch.object(
                h, "run_container", return_value=0
            ) as run,
        ):
            code = h.run_measurement(args, "measure")

        self.assertEqual(code, 0)
        command = run.call_args.args[3]
        self.assertEqual(
            command[command.index("--host-hostname") + 1],
            "home-workstation",
        )

    def test_versions_are_routed_per_language(self):
        args = h.parse_args([
            "measure",
            "--case", "factorial",
            "--protos-version", "0.3.1-SNAPSHOT",
            "--js-version", "25.4.4.1.1",
            "--python-version", "25.3.0",
            "--ruby-version", "40.1.1",
        ])

        with (
            mock.patch.object(
                h, "podman_binary", return_value="podman"
            ),
            mock.patch.object(h, "require_image"),
            mock.patch.object(
                h, "image_identity",
                return_value="sha256:" + "a" * 64,
            ),
            mock.patch.object(
                h, "product_directory",
                return_value=pathlib.Path("/fake/protos"),
            ),
            mock.patch.object(
                h, "run_container", return_value=0
            ) as run,
        ):
            code = h.run_measurement(args, "measure")

        self.assertEqual(code, 0)
        self.assertEqual(run.call_count, 4)

        expected_versions = {
            "protos": "0.3.1-SNAPSHOT",
            "js": "25.4.4.1.1",
            "python": "25.3.0",
            "ruby": "40.1.1",
        }

        seen_languages = set()
        for call in run.call_args_list:
            command = call.args[3]
            language = command[command.index("--language") + 1]
            version = command[command.index("--version") + 1]
            self.assertNotIn(language, seen_languages)
            seen_languages.add(language)
            self.assertEqual(version, expected_versions[language])
            self.assertEqual(
                call.args[1],
                {
                    "protos": args.protos_image,
                    "js": args.image,
                    "python": args.image,
                    "ruby": args.ruby_image,
                }[language],
            )
        self.assertEqual(seen_languages, set(expected_versions))

    def test_temperature_is_forwarded_to_measurement(self):
        args = h.parse_args([
            "measure",
            "--case", "factorial",
            "--language", "js",
            "--temperature", "cold",
        ])

        with (
            mock.patch.object(
                h, "podman_binary", return_value="podman"
            ),
            mock.patch.object(h, "require_image"),
            mock.patch.object(
                h, "image_identity",
                return_value="sha256:" + "a" * 64,
            ),
            mock.patch.object(
                h, "run_container", return_value=0
            ) as run,
        ):
            code = h.run_measurement(args, "measure")

        self.assertEqual(code, 0)

        command = run.call_args.args[3]
        self.assertEqual(
            command[command.index("--temperature") + 1],
            "cold",
        )

    def test_correctness_rejects_temperature_selection(self):
        args = h.parse_args([
            "correctness",
            "--temperature", "cold",
        ])

        with self.assertRaises(h.HarnessError):
            h.run_measurement(args, "correctness")

    def test_graph_analysis_does_not_use_runner_image(self):
        args = h.parse_args(["graphs-analyze"])
        result = subprocess.CompletedProcess([], 0)

        with (
            mock.patch.object(
                h.subprocess, "run", return_value=result
            ) as run,
            mock.patch.object(
                h, "podman_binary",
                side_effect=AssertionError("unexpected runner"),
            ),
        ):
            code = h.run_graphs(args)

        self.assertEqual(code, 0)
        command = run.call_args.args[0]
        self.assertIn("measure_graphs.py", command[1])
        self.assertIn("analyze", command)
        self.assertNotIn("podman", command)

    def test_image_build_is_explicit(self):
        args = [
            "image-build",
            "--image", h.DEFAULT_IMAGE,
        ]
        result = subprocess.CompletedProcess([], 0)

        with (
            mock.patch.object(
                h, "podman_binary", return_value="podman"
            ),
            mock.patch.object(
                h.subprocess, "run", return_value=result
            ) as run,
        ):
            code = h.main(args)

        self.assertEqual(code, 0)
        command = run.call_args.args[0]
        self.assertEqual(command[:2], ["podman", "build"])

    def test_all_runtime_images_are_unique_and_protos_first(self):
        args = h.parse_args(["image-status", "--language", "all"])

        self.assertEqual(
            h.selected_runtime_images(args),
            (
                (h.DEFAULT_PROTOS_IMAGE, "Containerfile.protos"),
                (h.DEFAULT_IMAGE, "Containerfile"),
                (h.DEFAULT_RUBY_IMAGE, "Containerfile.ruby"),
            ),
        )

    def test_image_status_all_checks_every_runtime(self):
        with (
            mock.patch.object(
                h, "podman_binary", return_value="podman"
            ),
            mock.patch.object(
                h, "image_present",
                side_effect=[True, False, True],
            ) as present,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            code = h.main(["image-status", "--language", "all"])

        self.assertEqual(code, 3)

        self.assertEqual(
            [call.args[1] for call in present.call_args_list],
            [
                h.DEFAULT_PROTOS_IMAGE,
                h.DEFAULT_IMAGE,
                h.DEFAULT_RUBY_IMAGE,
            ],
        )

    def test_image_build_all_builds_each_runtime_once(self):
        with (
            mock.patch.object(
                h, "podman_binary", return_value="podman"
            ),
            mock.patch.object(
                h.subprocess, "run",
                return_value=subprocess.CompletedProcess([], 0),
            ) as run,
        ):
            code = h.main(["image-build", "--language", "all"])

        self.assertEqual(code, 0)
        self.assertEqual(run.call_count, 3)

        self.assertEqual(
            [
                call.args[0][call.args[0].index("--tag") + 1]
                for call in run.call_args_list
            ],
            [
                h.DEFAULT_PROTOS_IMAGE,
                h.DEFAULT_IMAGE,
                h.DEFAULT_RUBY_IMAGE,
            ],
        )

    def test_explicit_peer_container_can_use_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.CompletedProcess([], 0)

            with (
                mock.patch.object(h, "ROOT", pathlib.Path(tmp)),
                mock.patch.object(h, "require_image"),
                mock.patch.object(
                    h.subprocess, "run", return_value=result
                ) as run,
            ):
                code = h.run_container(
                    "podman", h.DEFAULT_IMAGE, None,
                    ["harness/measure_protos.py", "--prepare-peer"],
                    allow_network=True,
                )

        self.assertEqual(code, 0)
        command = run.call_args.args[0]
        self.assertIn("--pull=never", command)
        self.assertNotIn("--network=none", command)
        self.assertNotIn("build", command)

    def test_peer_prepare_routes_all_peer_versions(self):
        args = h.parse_args([
            "peer-prepare",
            "--language", "all",
            "--js-version", "25.4.4.1.1",
            "--python-version", "25.4.4.1.1",
            "--ruby-version", "40.1.1",
        ])

        with (
            mock.patch.object(
                h, "podman_binary", return_value="podman"
            ),
            mock.patch.object(h, "require_image"),
            mock.patch.object(
                h, "run_container", return_value=0
            ) as run,
        ):
            code = h.run_peer_prepare(args)

        self.assertEqual(code, 0)
        self.assertEqual(run.call_count, 3)

        expected_versions = {
            "js": "25.4.4.1.1",
            "python": "25.4.4.1.1",
            "ruby": "40.1.1",
        }
        seen_languages = set()
        for call in run.call_args_list:
            arguments = call.args[3]
            self.assertIn("--prepare-peer", arguments)
            language = arguments[arguments.index("--language") + 1]
            self.assertNotIn(language, seen_languages)
            seen_languages.add(language)
            self.assertEqual(
                arguments[arguments.index("--version") + 1],
                expected_versions[language],
            )
            self.assertEqual(
                call.args[1],
                args.ruby_image if language == "ruby" else args.image,
            )
            self.assertEqual(
                call.kwargs["allow_network"], language != "ruby",
            )
        self.assertEqual(seen_languages, set(expected_versions))

    def test_peer_prepare_rejects_protos(self):
        args = h.parse_args([
            "peer-prepare", "--language", "protos"
        ])

        with self.assertRaisesRegex(
            h.HarnessError, "PEER_PREPARE_LANGUAGE"
        ):
            h.run_peer_prepare(args)


class MakefileContractTest(unittest.TestCase):
    def test_root_makefile_uses_one_harness(self):
        content = (ROOT / "Makefile").read_text(
            encoding="utf-8"
        )

        self.assertIn("HARNESS := benchmark.py", content)
        self.assertNotIn("include docker/Makefile", content)

        for target in (
            "help:",
            "validate:",
            "correctness:",
            "measure:",
            "smoke:",
            "graphs-capture:",
            "graphs-analyze:",
            "graphs-summarize:",
            "graphs-verify:",
            "image-status:",
            "image-build:",
        ):
            self.assertIn(target, content)



class BytecodeHostContractTest(unittest.TestCase):
    def test_bytecode_capture_uses_existing_runner(self):
        args = h.parse_args([
            "bytecode-capture",
            "--case", "factorial",
            "--language", "protos",
            "--bytecode-calls", "123",
        ])

        with (
            mock.patch.object(
                h, "podman_binary", return_value="podman"
            ),
            mock.patch.object(h, "require_image"),
            mock.patch.object(
                h,
                "product_directory",
                return_value=pathlib.Path("/fake/product"),
            ),
            mock.patch.object(
                h, "run_container", return_value=0
            ) as run,
        ):
            self.assertEqual(h.run_bytecode(args), 0)

        command = run.call_args.args[3]
        self.assertEqual(command[1], "bytecode")
        self.assertIn("--calls", command)
        self.assertIn("123", command)
        self.assertNotIn("--tier", command)

    def test_peer_diagnostic_needs_no_product(self):
        args = h.parse_args([
            "bytecode-capture",
            "--case", "factorial",
            "--language", "js",
            "--js-version", "25.4.4.1.1",
        ])

        with (
            mock.patch.object(
                h, "podman_binary", return_value="podman"
            ),
            mock.patch.object(h, "require_image"),
            mock.patch.object(
                h, "product_directory",
                side_effect=AssertionError("Unexpected product"),
            ),
            mock.patch.object(
                h, "run_container", return_value=0
            ) as run,
        ):
            self.assertEqual(h.run_bytecode(args), 0)

        self.assertIsNone(run.call_args.args[2])
        command = run.call_args.args[3]
        self.assertIn("--version", command)
        self.assertIn("25.4.4.1.1", command)


class ColdHostContractTest(unittest.TestCase):
    def test_cold_capture_is_routed_through_podman(self):
        args = h.parse_args([
            "cold-capture",
            "--case", "factorial",
            "--language", "js",
            "--tier", "1",
            "--root", "run",
            "--warmup-calls", "25",
            "--invocations", "500",
        ])

        with (
            mock.patch.object(
                h, "podman_binary",
                return_value="podman",
            ),
            mock.patch.object(h, "require_image"),
            mock.patch.object(
                h, "product_directory",
                return_value=pathlib.Path("/fake/protos"),
            ),
            mock.patch.object(
                h, "run_container",
                return_value=0,
            ) as run,
        ):
            code = h.run_cold(args)

        self.assertEqual(code, 0)
        self.assertEqual(run.call_count, 1)

        command = run.call_args.args[3]
        self.assertIn("harness/measure_graphs.py", command)
        self.assertIn("cold", command)
        self.assertIn("--tier", command)
        self.assertIn("1", command)
        self.assertIn("--root", command)
        self.assertIn("run", command)
        self.assertIn("--warmup-calls", command)
        self.assertIn("25", command)
        self.assertIn("--invocations", command)
        self.assertIn("500", command)

    def test_cold_capture_requires_one_language(self):
        args = h.parse_args([
            "cold-capture",
            "--case", "factorial",
        ])

        with self.assertRaises(h.HarnessError):
            h.run_cold(args)

    def test_cold_analysis_runs_on_host(self):
        result = subprocess.CompletedProcess([], 0)

        for action in ("cold-analyze", "cold-summarize"):
            args = h.parse_args([action])

            with (
                mock.patch.object(
                    h.subprocess, "run",
                    return_value=result,
                ) as run,
                mock.patch.object(
                    h, "podman_binary",
                    side_effect=AssertionError(
                        "unexpected runner"
                    ),
                ),
            ):
                code = h.run_cold(args)

            self.assertEqual(code, 0)
            command = run.call_args.args[0]
            self.assertIn("measure_graphs.py", command[1])



class StructuralReportHostContractTest(unittest.TestCase):
    def test_structural_report_runs_on_host_without_runner(self):
        args = h.parse_args([
            "structural-report",
            "--case", "factorial",
            "--language", "protos",
        ])

        result = subprocess.CompletedProcess([], 0)

        with (
            mock.patch.object(
                h.subprocess,
                "run",
                return_value=result,
            ) as run,
            mock.patch.object(
                h,
                "podman_binary",
                side_effect=AssertionError(
                    "Podman must not be used"
                ),
            ),
            mock.patch.object(
                h,
                "run_container",
                side_effect=AssertionError(
                    "The runner must not be used"
                ),
            ),
        ):
            code = h.run_structural_report(args)

        self.assertEqual(code, 0)

        command = run.call_args.args[0]

        self.assertIn("measure_graphs.py", command[1])
        self.assertIn("structural-report", command)
        self.assertIn("--tier1", command)
        self.assertIn("--tier2", command)
        self.assertIn("--output", command)
        self.assertIn("factorial", command)
        self.assertIn("protos", command)




class ProductPreparationHostTest(unittest.TestCase):
    def test_product_prepare_uses_network_only_for_preparation(self):
        args = h.parse_args([
            "product-prepare",
            "--product", "/fake/protos",
        ])

        with (
            mock.patch.object(
                h, "podman_binary", return_value="podman"
            ),
            mock.patch.object(h, "require_image"),
            mock.patch.object(
                h, "product_directory",
                return_value=pathlib.Path("/fake/protos"),
            ),
            mock.patch.object(
                h, "run_container", return_value=0
            ) as run,
        ):
            code = h.run_product_prepare(args)

        self.assertEqual(code, 0)
        arguments = run.call_args.args[3]

        self.assertIn("--prepare-product", arguments)
        self.assertIn("--dir", arguments)
        self.assertNotIn("--workload", arguments)
        self.assertNotIn("--output", arguments)
        self.assertTrue(run.call_args.kwargs["allow_network"])

    def test_product_prepare_preserves_requested_version(self):
        args = h.parse_args([
            "product-prepare",
            "--protos-version", "0.3.400",
        ])

        with (
            mock.patch.object(
                h, "podman_binary", return_value="podman"
            ),
            mock.patch.object(h, "require_image"),
            mock.patch.object(
                h, "product_directory",
                return_value=pathlib.Path("/fake/protos"),
            ),
            mock.patch.object(
                h, "run_container", return_value=0
            ) as run,
        ):
            h.run_product_prepare(args)

        arguments = run.call_args.args[3]
        self.assertIn("--version", arguments)
        self.assertIn("0.3.400", arguments)



if __name__ == "__main__":
    unittest.main()



class BytecodePreparationHostContractTest(unittest.TestCase):

    def test_preparation_routes_through_existing_runner(self):
        args = h.parse_args([
            "bytecode-prepare",
            "--bytecode-version",
            "25.4.4.1.1",
        ])

        with (
            mock.patch.object(
                h, "podman_binary", return_value="podman"
            ),
            mock.patch.object(h, "require_image"),
            mock.patch.object(
                h, "run_container", return_value=0
            ) as run,
        ):
            self.assertEqual(
                h.run_bytecode_prepare(args), 0
            )

        self.assertEqual(run.call_count, 2)

        prepare = run.call_args_list[0]
        check = run.call_args_list[1]

        self.assertEqual(
            prepare.args[3][1],
            "prepare",
        )
        self.assertTrue(
            prepare.kwargs["allow_network"]
        )

        self.assertEqual(
            check.args[3][1],
            "check",
        )
        self.assertFalse(
            check.kwargs["allow_network"]
        )

        self.assertIsNone(prepare.args[2])
        self.assertIsNone(check.args[2])

    def test_failed_preparation_does_not_attempt_check(self):
        args = h.parse_args([
            "bytecode-prepare",
            "--bytecode-version",
            "25.4.4.1.1",
        ])

        with (
            mock.patch.object(
                h, "podman_binary", return_value="podman"
            ),
            mock.patch.object(h, "require_image"),
            mock.patch.object(
                h, "run_container", return_value=7
            ) as run,
        ):
            self.assertEqual(
                h.run_bytecode_prepare(args), 7
            )

        run.assert_called_once()
        self.assertTrue(
            run.call_args.kwargs["allow_network"]
        )

    def test_invalid_version_does_not_start_runner(self):
        args = h.parse_args([
            "bytecode-prepare",
            "--bytecode-version",
            "../invalid",
        ])

        with mock.patch.object(
            h, "run_container"
        ) as run:
            with self.assertRaises(h.HarnessError):
                h.run_bytecode_prepare(args)

        run.assert_not_called()


class ColdJvmOptionForwardingTest(unittest.TestCase):
    def test_dash_prefixed_option_reaches_container(self):
        option = (
            "-Dpolyglot.bench-bytecode-size."
            "TraceCallTargets=true"
        )

        args = h.parse_args([
            "cold-capture",
            "--case", "fibonacci",
            "--language", "protos",
            f"--jvm-option={option}",
        ])

        self.assertEqual(args.jvm_option, [option])

        with (
            mock.patch.object(
                h, "podman_binary", return_value="podman"
            ),
            mock.patch.object(h, "require_image"),
            mock.patch.object(
                h, "product_directory",
                return_value=ROOT / "fake-product"
            ),
            mock.patch.object(
                h, "run_container", return_value=0
            ) as runner,
        ):
            self.assertEqual(h.run_cold(args), 0)

        forwarded = runner.call_args.args[3]
        self.assertEqual(
            forwarded.count(f"--jvm-option={option}"),
            1,
        )
        self.assertNotIn("--jvm-option", forwarded)


class MeasureJvmOptionForwardingTest(unittest.TestCase):
    def forwarded(self, command, *options):
        args = h.parse_args([
            command,
            "--case", "method-call",
            "--language", "protos",
            *(f"--jvm-option={option}" for option in options),
        ])

        with (
            mock.patch.object(
                h, "podman_binary", return_value="podman"
            ),
            mock.patch.object(h, "require_image"),
            mock.patch.object(
                h, "image_identity", return_value="sha256:fake"
            ),
            mock.patch.object(
                h, "product_directory",
                return_value=ROOT / "fake-product"
            ),
            mock.patch.object(
                h, "run_container", return_value=0
            ) as runner,
        ):
            self.assertEqual(h.run_measurement(args, command), 0)

        return runner.call_args.args[3]

    def test_repeated_options_reach_measure_in_order(self):
        first = "-Dpolyglot.engine.MultiTier=false"
        second = "-Dpolyglot.engine.TraceCompilation=true"

        forwarded = self.forwarded("measure", first, second)

        options = [
            item for item in forwarded
            if item.startswith("--jvm-option")
        ]
        self.assertEqual(
            options,
            [f"--jvm-option={first}", f"--jvm-option={second}"],
        )

    def test_measure_without_options_forwards_none(self):
        forwarded = self.forwarded("measure")

        self.assertFalse(
            any(item.startswith("--jvm-option") for item in forwarded)
        )

    def test_correctness_does_not_forward_options(self):
        forwarded = self.forwarded(
            "correctness", "-Dpolyglot.engine.MultiTier=false"
        )

        self.assertFalse(
            any(item.startswith("--jvm-option") for item in forwarded)
        )


class MeasureDiagnosticForwardingTest(unittest.TestCase):
    def forwarded(self, command, *extra):
        args = h.parse_args([
            command,
            "--case", "fibonacci",
            "--language", "protos",
            *extra,
        ])

        with (
            mock.patch.object(
                h, "podman_binary", return_value="podman"
            ),
            mock.patch.object(h, "require_image"),
            mock.patch.object(
                h, "image_identity", return_value="sha256:fake"
            ),
            mock.patch.object(
                h, "product_directory",
                return_value=ROOT / "fake-product"
            ),
            mock.patch.object(
                h, "run_container", return_value=0
            ) as runner,
        ):
            self.assertEqual(h.run_measurement(args, command), 0)

        return runner.call_args.args[3]

    def test_diagnostic_affinity_reaches_measure(self):
        forwarded = self.forwarded(
            "measure", "--diagnostic", "--diagnostic-affinity", "C"
        )

        self.assertIn("--diagnostic", forwarded)
        index = forwarded.index("--diagnostic-affinity")
        self.assertEqual("C", forwarded[index + 1])

    def test_plain_measure_forwards_no_diagnostic(self):
        forwarded = self.forwarded("measure")

        self.assertNotIn("--diagnostic", forwarded)
        self.assertNotIn("--diagnostic-affinity", forwarded)

    def test_dirty_product_flag_reaches_measure_and_correctness(self):
        for command in ("measure", "correctness"):
            forwarded = self.forwarded(command, "--allow-dirty-product")

            self.assertIn("--allow-dirty-product", forwarded)

    def test_plain_measure_does_not_allow_dirty_product(self):
        self.assertNotIn("--allow-dirty-product", self.forwarded("measure"))

    def test_correctness_does_not_forward_diagnostic(self):
        forwarded = self.forwarded("correctness", "--diagnostic")

        self.assertNotIn("--diagnostic", forwarded)
