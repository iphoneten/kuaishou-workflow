import importlib
import unittest


def demo_story():
    return {
        'title': '一件包裹的旅程', 'slug': 'parcel-demo',
        'visuals_module': 'logistics_visuals', 'visual_theme': 'logistics',
        'caption': '原创动画示意，AI配音；不代表现场实拍。',
        'source_registry': [],
        'shots': [
            {'scene': 'parcel_network', 'headline': '一件包裹的旅程',
             'sentences': ['这是一张寄递网络示意图。'], 'sources': []},
            {'scene': 'logistics_outro', 'headline': '向劳动者致敬',
             'sentences': ['关注我不迷路。'], 'sources': []},
        ],
    }


class StoryDefinitionTests(unittest.TestCase):
    def module(self):
        try:
            return importlib.import_module('kuaishou_workflow.story')
        except ImportError:
            self.fail('缺少统一分镜输入校验')

    def test_rejects_path_traversal_slug_without_normalizing(self):
        story = demo_story()
        story['slug'] = '../private'
        with self.assertRaisesRegex(ValueError, 'slug'):
            self.module().validate_definition(story)

    def test_rejects_unregistered_source_references(self):
        story = demo_story()
        story['shots'][0]['sources'] = [123]
        with self.assertRaisesRegex(ValueError, '来源'):
            self.module().validate_definition(story)

    def test_empty_narration_is_rejected_before_generation(self):
        story = demo_story()
        story['shots'][0]['sentences'] = []
        with self.assertRaisesRegex(ValueError, '旁白'):
            self.module().validate_definition(story)

    def test_evidence_quote_must_appear_in_registered_text(self):
        story = demo_story()
        story['source_registry'] = [{'id': 1, 'title': 'test fixture',
            'url': 'https://example.org/source', 'quote': 'not in source',
            'evidence': 'fixture evidence', 'retrieved_at': '2026-12-22'}]
        story['shots'][0]['sources'] = [1]
        with self.assertRaisesRegex(ValueError, '证据'):
            self.module().validate_definition(story)

    def test_missing_optional_source_registry_is_materialized(self):
        story = demo_story()
        del story['source_registry']
        result = self.module().validate_definition(story)
        self.assertEqual(result['source_registry'], [])
        self.assertNotIn('source_registry', story)
