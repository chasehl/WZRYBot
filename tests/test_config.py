from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from config import load_config


class ConfigTests(unittest.TestCase):
    def test_android_15_safe_capture_is_the_default(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            config = load_config()

        self.assertEqual(
            "Android:///?cap_method=ADBCAP&ori_method=ADBORI",
            config.device_uri,
        )
        self.assertEqual(0.5, config.single_find_timeout)
        self.assertEqual(6.0, config.default_loop_hours)
        self.assertEqual(3, config.max_consecutive_failures)

    def test_device_uri_can_still_be_overridden(self) -> None:
        custom_uri = (
            "Android://127.0.0.1:5037/serial"
            "?cap_method=ADBCAP&ori_method=ADBORI"
        )
        with patch.dict(os.environ, {"WZRY_DEVICE_URI": custom_uri}):
            config = load_config()

        self.assertEqual(custom_uri, config.device_uri)


if __name__ == "__main__":
    unittest.main()
