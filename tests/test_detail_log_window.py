from __future__ import annotations

import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from bot.detail_log_window import DetailLogWindow


class DetailLogWindowTests(unittest.TestCase):
    @patch("bot.detail_log_window.subprocess.Popen")
    def test_open_starts_only_a_powershell_log_tail(self, popen: Mock) -> None:
        process = Mock()
        popen.return_value = process

        with TemporaryDirectory() as temp_dir:
            log_file = Path(temp_dir) / "run.log"
            log_file.touch()
            window = DetailLogWindow.open(log_file)

        self.assertIs(process, window.process)
        command = popen.call_args.args[0]
        self.assertEqual("powershell.exe", command[0])
        self.assertIn("Get-Content", command[-1])
        self.assertIn("-Wait", command[-1])
        self.assertEqual(
            subprocess.CREATE_NEW_CONSOLE,
            popen.call_args.kwargs["creationflags"],
        )

    @patch("bot.detail_log_window.time.sleep")
    def test_normal_close_waits_then_terminates(self, sleep: Mock) -> None:
        process = Mock()
        process.poll.return_value = None
        window = DetailLogWindow(process)

        window.close_after(10.0)

        sleep.assert_called_once_with(10.0)
        process.terminate.assert_called_once_with()
        process.wait.assert_called_once_with(timeout=3.0)


if __name__ == "__main__":
    unittest.main()
