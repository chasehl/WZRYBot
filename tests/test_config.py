from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from config import load_config, template_map, templates_for_profile
from main import build_parser


class ConfigTests(unittest.TestCase):
    def test_cli_defaults_to_mumu_profile(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            args = build_parser().parse_args(["--validate-only"])

        self.assertEqual("mumu", args.profile)

    def test_android_15_safe_capture_is_the_default(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            config = load_config("phone")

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
            config = load_config("phone")

        self.assertEqual(custom_uri, config.device_uri)

    def test_mumu_profile_uses_independent_paths_and_default_port(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            config = load_config("mumu", 0)

        self.assertEqual("mumu", config.runtime_profile)
        self.assertEqual("images_mumu", config.images_dir.name)
        self.assertEqual("mumu", config.logs_dir.name)
        self.assertEqual("mumu", config.reports_dir.name)
        self.assertIn("127.0.0.1:16384", config.device_uri)

    def test_mumu_multi_instance_default_port_changes_by_index(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            config = load_config("mumu", 1)

        self.assertIn("127.0.0.1:16416", config.device_uri)

    def test_invalid_profile_and_instance_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            load_config("unknown")
        with self.assertRaises(ValueError):
            load_config("mumu", -1)

    def test_mumu_native_templates_use_emulator_resolution(self) -> None:
        phone = template_map(templates_for_profile("phone"))
        mumu = template_map(templates_for_profile("mumu"))

        for name in (
            "ai_mode",
            "bronze_difficulty",
            "hero_first",
            "hero_selection_anchor",
            "result_victory_title",
            "result_continue_1",
        ):
            self.assertEqual((2800, 1272), phone[name].resolution)
            self.assertEqual((1920, 1092), mumu[name].resolution)
            self.assertIsNone(mumu[name].record_pos)


if __name__ == "__main__":
    unittest.main()
