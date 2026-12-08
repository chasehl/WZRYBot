from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bot.mumu_runtime import MuMuRuntime, MuMuRuntimeError


def completed(stdout: str = "", returncode: int = 0) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess([], returncode, stdout=stdout, stderr="")


def info_payload(*, running: bool, state: str, port: int = 16384) -> str:
    return json.dumps(
        {
            "is_process_started": running,
            "player_state": state,
            "adb_port": port,
        }
    )


class MuMuRuntimeTests(unittest.TestCase):
    def test_reuses_running_instance_and_connects_adb(self) -> None:
        runtime = MuMuRuntime(Path("mumu-cli.exe"))
        ready = completed(info_payload(running=True, state="start_finished"))

        with patch("bot.mumu_runtime.subprocess.run", side_effect=[ready, ready, completed()]) as run:
            device_uri = runtime.ensure_started()

        self.assertFalse(runtime.started_here)
        self.assertIn("127.0.0.1:16384", device_uri)
        commands = [call.args[0] for call in run.call_args_list]
        self.assertNotIn(
            ["mumu-cli.exe", "control", "-v", "0", "launch"],
            commands,
        )
        self.assertIn(
            ["mumu-cli.exe", "adb", "-v", "0", "-c", "connect"],
            commands,
        )

    def test_starts_and_only_then_shuts_down_owned_instance(self) -> None:
        runtime = MuMuRuntime(Path("mumu-cli.exe"))
        stopped = completed(info_payload(running=False, state="stopped"))
        ready = completed(info_payload(running=True, state="start_finished"))

        with patch(
            "bot.mumu_runtime.subprocess.run",
            side_effect=[stopped, completed(), ready, completed(), completed()],
        ) as run:
            runtime.ensure_started()
            runtime.shutdown_if_started_here()

        commands = [call.args[0] for call in run.call_args_list]
        self.assertIn(
            ["mumu-cli.exe", "control", "-v", "0", "launch"],
            commands,
        )
        self.assertEqual(
            ["mumu-cli.exe", "control", "-v", "0", "shutdown"],
            commands[-1],
        )
        self.assertFalse(runtime.started_here)

    def test_discover_accepts_explicit_cli_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            cli = Path(temp_dir) / "mumu-cli.exe"
            cli.touch()
            runtime = MuMuRuntime.discover(2, str(cli))

        self.assertEqual(cli, runtime.cli_path)
        self.assertEqual(2, runtime.vm_index)

    def test_nonzero_cli_exit_is_reported(self) -> None:
        runtime = MuMuRuntime(Path("mumu-cli.exe"))
        failed = subprocess.CompletedProcess(
            [], 3, stdout="", stderr="instance not found"
        )
        with patch("bot.mumu_runtime.subprocess.run", return_value=failed):
            with self.assertRaisesRegex(MuMuRuntimeError, "instance not found"):
                runtime.info()


if __name__ == "__main__":
    unittest.main()
