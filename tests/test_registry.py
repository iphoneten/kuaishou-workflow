"""Reviewed legacy keys resolve only to fixed package-local art modules."""
import importlib
import unittest
from unittest import mock


class RegistryTests(unittest.TestCase):
    def registry(self):
        try:
            return importlib.import_module("kuaishou_workflow.registry")
        except ModuleNotFoundError:
            self.fail("缺少包内显式主题画面白名单")

    def test_legacy_pairs_load_their_own_package_local_visuals(self):
        registry = self.registry()
        self.assertEqual(registry.APPROVED_VISUALS, {
            "explain_visuals": "down_jacket", "logistics_visuals": "logistics",
            "enso_visuals": "enso_winter",
            "sky_visuals": "sky_colors",
            "straw_visuals": "straw_refraction",
        })
        self.assertTrue(callable(getattr(registry, "load_visuals", None)), "缺少画面白名单加载器")
        expected_scenes = {"down_jacket": 6, "logistics": 6, "enso_winter": 5,
                           "sky_colors": 6, "straw_refraction": 6}
        for legacy, theme in registry.APPROVED_VISUALS.items():
            with self.subTest(legacy=legacy, theme=theme):
                module = registry.load_visuals(legacy, theme)
                self.assertEqual(module.__name__, "kuaishou_workflow.visuals." + theme)
                self.assertTrue(callable(module.render_scene))
                self.assertEqual(len(module.SCENES), expected_scenes[theme])

    def test_unknown_or_mismatched_tokens_never_reach_python_import(self):
        registry = self.registry()
        cases = (("os", "logistics"), ("logistics_visuals", "down_jacket"),
                 ("kuaishou_workflow.visuals.logistics", "logistics"),
                 ([], "logistics"), ("logistics_visuals", None))
        with mock.patch.dict(registry.APPROVED_VISUALS, {"os": "logistics"}), \
                mock.patch.object(registry.importlib, "import_module") as importer:
            for module_name, theme in cases:
                with self.subTest(module_name=module_name, theme=theme):
                    with self.assertRaises(Exception) as failure:
                        registry.load_visuals(module_name, theme)
                    self.assertIsInstance(failure.exception, ValueError, "应清楚拒绝未知主题键")
                    self.assertIn("主题", str(failure.exception))
            importer.assert_not_called()


if __name__ == "__main__":
    unittest.main()
