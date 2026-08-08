from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import check_env  # noqa: E402
import libreoffice_runtime  # noqa: E402
import render_preview  # noqa: E402
import run_node_with_deps  # noqa: E402


class WslDetectionTests(unittest.TestCase):
    def test_detects_wsl_from_environment(self) -> None:
        self.assertTrue(
            libreoffice_runtime.running_in_wsl(
                {"WSL_DISTRO_NAME": "Ubuntu"}, release="6.6.0-generic"
            )
        )

    def test_detects_wsl_from_kernel_release(self) -> None:
        self.assertTrue(
            libreoffice_runtime.running_in_wsl({}, release="5.15.153.1-microsoft-standard-WSL2")
        )

    def test_does_not_label_native_linux_as_wsl(self) -> None:
        self.assertFalse(
            libreoffice_runtime.running_in_wsl({}, release="6.8.0-ubuntu-generic")
        )

    def test_wsl_capability_does_not_claim_windows_powerpoint(self) -> None:
        with patch.object(
            check_env, "libreoffice_executable", return_value=Path("/usr/bin/soffice")
        ):
            result = check_env.platform_native_powerpoint_available("Linux", wsl=True)

        self.assertEqual(result["name"], "WSL LibreOffice renderer")
        self.assertTrue(result["ok"])
        self.assertIn("native Windows PowerShell", result["detail"])


class EnvironmentProbeTests(unittest.TestCase):
    def test_windows_powerpoint_probe_times_out_as_unavailable(self) -> None:
        with patch.object(check_env.platform, "system", return_value="Windows"), patch.object(
            check_env.shutil, "which", return_value="powershell.exe"
        ), patch.object(
            check_env.subprocess,
            "run",
            side_effect=subprocess.TimeoutExpired("powershell", 30),
        ):
            self.assertFalse(check_env.has_windows_powerpoint_com())

    def test_windows_powerpoint_probe_releases_com(self) -> None:
        captured: dict[str, object] = {}

        def fake_run(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess:
            captured["command"] = command
            return subprocess.CompletedProcess(command, 0, "", "")

        with patch.object(check_env.platform, "system", return_value="Windows"), patch.object(
            check_env.shutil, "which", return_value="powershell.exe"
        ), patch.object(check_env.subprocess, "run", side_effect=fake_run):
            self.assertTrue(check_env.has_windows_powerpoint_com())

        script = captured["command"][-1]
        self.assertIn("FinalReleaseComObject($pp)", script)
        self.assertIn("WaitForPendingFinalizers", script)

    def test_node_probe_times_out_as_unavailable(self) -> None:
        with patch.object(check_env.shutil, "which", return_value="node"), patch.object(
            check_env, "npm_global_root", return_value=None
        ), patch.object(
            check_env.subprocess,
            "run",
            side_effect=subprocess.TimeoutExpired("node", 15),
        ):
            self.assertFalse(check_env.node_can_resolve("pptxgenjs"))


class NodeBuilderRuntimeTests(unittest.TestCase):
    def test_wrapper_preloads_image_policy_and_passes_resolved_script(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            script = Path(temp) / "build deck.js"
            script.write_text("", encoding="utf-8")
            captured: dict[str, object] = {}

            def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess:
                captured["command"] = command
                captured["env"] = kwargs["env"]
                return subprocess.CompletedProcess(command, 0, "", "")

            with patch.object(
                run_node_with_deps.shutil, "which", return_value="node"
            ), patch.object(
                run_node_with_deps, "npm_global_root", return_value=None
            ), patch.object(
                run_node_with_deps.subprocess, "run", side_effect=fake_run
            ), patch.object(
                sys, "argv", ["run_node_with_deps.py", str(script), "--flag"]
            ):
                self.assertEqual(run_node_with_deps.main(), 0)

        command = captured["command"]
        environment = captured["env"]
        self.assertEqual(command[0], "node")
        self.assertEqual(command[1], "--require")
        self.assertEqual(Path(command[2]).name, "image_size_policy.cjs")
        self.assertEqual(command[3], str(script))
        self.assertEqual(command[4], "--flag")
        self.assertEqual(environment["DEEPPPT_NODE_SCRIPT"], str(script.resolve()))


class LibreOfficeRuntimeTests(unittest.TestCase):
    def test_explicit_libreoffice_override_has_priority(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            executable = Path(temp) / "custom-soffice"
            executable.write_bytes(b"")
            with patch.dict(
                os.environ, {"DEEPPPT_LIBREOFFICE": str(executable)}, clear=True
            ), patch.object(libreoffice_runtime.shutil, "which", return_value=None):
                found = libreoffice_runtime.find_libreoffice()

        self.assertEqual(found, executable)

    def test_finds_standard_windows_installation(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            executable = Path(temp) / "LibreOffice" / "program" / "soffice.exe"
            executable.parent.mkdir(parents=True)
            executable.write_bytes(b"")
            with patch.object(libreoffice_runtime.shutil, "which", return_value=None), patch.object(
                libreoffice_runtime.platform, "system", return_value="Windows"
            ), patch.dict(os.environ, {"PROGRAMFILES": temp}, clear=True):
                found = libreoffice_runtime.find_libreoffice()

        self.assertEqual(found, executable)

    def test_finds_user_local_windows_installation(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            executable = (
                Path(temp)
                / "Programs"
                / "LibreOffice"
                / "program"
                / "soffice.exe"
            )
            executable.parent.mkdir(parents=True)
            executable.write_bytes(b"")
            with patch.object(
                libreoffice_runtime.shutil, "which", return_value=None
            ), patch.object(
                libreoffice_runtime.platform, "system", return_value="Windows"
            ), patch.dict(os.environ, {"LOCALAPPDATA": temp}, clear=True):
                found = libreoffice_runtime.find_libreoffice()

        self.assertEqual(found, executable)

    def test_finds_user_local_macos_installation(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            executable = (
                home
                / "Applications"
                / "LibreOffice.app"
                / "Contents"
                / "MacOS"
                / "soffice"
            )
            executable.parent.mkdir(parents=True)
            executable.write_bytes(b"")
            with patch.object(libreoffice_runtime.shutil, "which", return_value=None), patch.object(
                libreoffice_runtime.platform, "system", return_value="Darwin"
            ), patch.object(libreoffice_runtime.Path, "home", return_value=home), patch.object(
                libreoffice_runtime.Path,
                "is_file",
                autospec=True,
                side_effect=lambda path: path == executable,
            ):
                found = libreoffice_runtime.find_libreoffice()

        self.assertEqual(found, executable)

    def test_conversion_uses_isolated_profile_and_impress_filter(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pptx = root / "deck.pptx"
            pdf = root / "output" / "deck.pdf"
            pptx.write_bytes(b"pptx")
            pdf.parent.mkdir()
            captured: dict[str, object] = {}

            def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess:
                captured["command"] = command
                captured["env"] = kwargs["env"]
                pdf.write_bytes(b"%PDF")
                return subprocess.CompletedProcess(command, 0, "", "")

            with patch.object(
                render_preview,
                "libreoffice_executable",
                return_value=Path("/opt/libreoffice/soffice"),
            ), patch.object(render_preview.subprocess, "run", side_effect=fake_run):
                converted = render_preview._convert_with_libreoffice(pptx, pdf)

        command = captured["command"]
        self.assertTrue(converted)
        self.assertTrue(
            any(str(item).startswith("-env:UserInstallation=file:") for item in command)
        )
        self.assertIn("pdf:impress_pdf_Export", command)
        self.assertEqual(captured["env"]["SAL_USE_VCLPLUGIN"], "svp")

    def test_conversion_does_not_accept_a_stale_pdf(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pptx = root / "deck.pptx"
            pdf = root / "deck.pdf"
            pptx.write_bytes(b"pptx")
            pdf.write_bytes(b"stale")
            with patch.object(
                render_preview,
                "libreoffice_executable",
                return_value=Path("/opt/libreoffice/soffice"),
            ), patch.object(
                render_preview.subprocess,
                "run",
                return_value=subprocess.CompletedProcess([], 0, "", ""),
            ):
                with self.assertRaisesRegex(RuntimeError, "conversion failed"):
                    render_preview._convert_with_libreoffice(pptx, pdf)

            self.assertFalse(pdf.exists())


class PowerPointRuntimeTests(unittest.TestCase):
    def test_renderer_labels_wsl_without_trying_windows_com(self) -> None:
        with patch.object(render_preview.platform, "system", return_value="Linux"), patch.object(
            render_preview, "running_in_wsl", return_value=True
        ), patch.object(
            render_preview, "_convert_with_libreoffice", return_value=True
        ), patch.object(
            render_preview, "_convert_with_windows_powerpoint"
        ) as windows_converter:
            backend = render_preview.convert_pptx_to_pdf(
                Path("deck.pptx"), Path("deck.pdf")
            )

        self.assertEqual(backend, "WSL LibreOffice")
        windows_converter.assert_not_called()

    def test_windows_powerpoint_command_quotes_paths_and_releases_com(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "O'Brien"
            root.mkdir()
            pptx = root / "deck.pptx"
            pdf = root / "deck.pdf"
            pptx.write_bytes(b"pptx")
            captured: dict[str, object] = {}

            def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess:
                captured["command"] = command
                pdf.write_bytes(b"%PDF")
                return subprocess.CompletedProcess(command, 0, "", "")

            with patch.object(render_preview.platform, "system", return_value="Windows"), patch.object(
                render_preview.shutil, "which", side_effect=lambda name: "powershell.exe"
                if name == "powershell"
                else None
            ), patch.object(render_preview.subprocess, "run", side_effect=fake_run):
                converted = render_preview._convert_with_windows_powerpoint(pptx, pdf)

        command = captured["command"]
        script = command[-1]
        self.assertTrue(converted)
        self.assertIn("-NonInteractive", command)
        self.assertIn("O''Brien", script)
        self.assertIn("$pres.SaveAs($outputPath, 32)", script)
        self.assertIn("FinalReleaseComObject($pres)", script)
        self.assertIn("FinalReleaseComObject($pp)", script)

    def test_macos_powerpoint_passes_paths_as_osascript_arguments(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            app = home / "Applications" / "Microsoft PowerPoint.app"
            app.mkdir(parents=True)
            pptx = home / 'deck "quoted".pptx'
            pdf = home / "preview" / "deck.pdf"
            pptx.write_bytes(b"pptx")
            pdf.parent.mkdir()
            captured: dict[str, object] = {}

            def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess:
                captured["command"] = command
                captured["script"] = kwargs["input"]
                captured["input_exists_during_run"] = Path(command[2]).exists()
                captured["input_bytes"] = Path(command[2]).read_bytes()
                Path(command[-1]).write_bytes(b"%PDF")
                return subprocess.CompletedProcess(command, 0, "", "")

            with patch.object(render_preview.platform, "system", return_value="Darwin"), patch.object(
                render_preview.Path, "home", return_value=home
            ), patch.object(
                render_preview.shutil,
                "which",
                side_effect=lambda name: "/usr/bin/osascript" if name == "osascript" else None,
            ), patch.object(render_preview.subprocess, "run", side_effect=fake_run):
                converted = render_preview._convert_with_macos_powerpoint(pptx, pdf)

        command = captured["command"]
        script = captured["script"]
        self.assertTrue(converted)
        self.assertEqual(command[:2], ["osascript", "-"])
        self.assertNotEqual(command[2], str(pptx))
        self.assertTrue(captured["input_exists_during_run"])
        self.assertEqual(captured["input_bytes"], b"pptx")
        self.assertNotIn(str(pptx), script)
        self.assertIn("presentationCountBeforeOpen", script)
        self.assertIn("repeat with attempt from 1 to 40", script)
        self.assertIn("delay 0.25", script)
        self.assertIn("presentation presentationCountAfterOpen", script)
        self.assertFalse(Path(command[2]).exists())
        self.assertFalse(Path(command[-1]).exists())


if __name__ == "__main__":
    unittest.main()
