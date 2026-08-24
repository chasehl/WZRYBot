from __future__ import annotations

import unittest
from pathlib import Path

from bot.airtest_gateway import TemplateRegistry
from config import TemplateSpec


class TemplateRegistryTests(unittest.TestCase):
    def test_reports_missing_required_but_not_optional_templates(self) -> None:
        registry = TemplateRegistry(
            Path("Z:/directory/that/does/not/exist"),
            (
                TemplateSpec("required", "required.png", required=True),
                TemplateSpec("optional", "optional.png", required=False),
            ),
        )

        missing = registry.missing_required()

        self.assertEqual(1, len(missing))
        self.assertEqual("required.png", missing[0].name)

    def test_rejects_unknown_template_name(self) -> None:
        registry = TemplateRegistry(Path("images"), ())

        with self.assertRaisesRegex(KeyError, "未注册的模板名称"):
            registry.path_for("unknown")


if __name__ == "__main__":
    unittest.main()

