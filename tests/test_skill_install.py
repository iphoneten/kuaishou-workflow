import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_story import demo_story

ROOT = Path(__file__).resolve().parents[1]


class SkillWrapperTests(unittest.TestCase):
    def test_packaged_skill_runs_existing_engine_without_copying_code(self):
        script = ROOT / 'skills/kuaishou-workflow/scripts/kw.py'
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            directory = Path(tmp)
            story = directory / 'story.json'
            story.write_text(json.dumps(demo_story(), ensure_ascii=False), encoding='utf-8')
            target = directory / 'not-created'
            result = subprocess.run([sys.executable, str(script), '--repo', str(ROOT),
                                     'run', '--story', str(story), '--output-dir', str(target), '--dry-run'],
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIs(json.loads(result.stdout)['publishes'], False)
            self.assertFalse(target.exists())
    def test_installer_places_skill_in_explicit_profile_without_secrets(self):
        installer = ROOT / 'scripts/install_skill.py'
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            home = Path(tmp) / 'hermes-home'
            result = subprocess.run([sys.executable, str(installer), '--hermes-home', str(home)],
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            location = Path(json.loads(result.stdout)['skill_dir'])
            self.assertEqual(location, (home / 'skills/creative/kuaishou-workflow').resolve())
            self.assertTrue((location / 'SKILL.md').is_file())
            self.assertTrue((location / 'scripts/kw.py').is_file())
            runtime = json.loads((location / 'assets/runtime.local.json').read_text())
            self.assertEqual(runtime['repository'], str(ROOT))
            self.assertNotIn('token', runtime)

    def test_installer_rejects_profile_symlink_escape_without_external_write(self):
        installer = ROOT / 'scripts/install_skill.py'
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            directory = Path(tmp)
            home = directory / 'hermes-home'
            outside = directory / 'outside'
            home.mkdir()
            outside.mkdir()
            (home / 'skills').mkdir()
            (home / 'skills/creative').symlink_to(outside, target_is_directory=True)

            result = subprocess.run([sys.executable, str(installer), '--hermes-home', str(home)],
                                    capture_output=True, text=True, timeout=30)

            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertFalse((outside / 'kuaishou-workflow').exists())
            self.assertEqual(list(outside.iterdir()), [])

    def test_kw_repo_override_uses_target_venv_not_installed_runtime_python(self):
        import importlib.util
        from unittest.mock import Mock, patch
        script = ROOT / 'skills/kuaishou-workflow/scripts/kw.py'
        spec = importlib.util.spec_from_file_location('kw_skill_wrapper_override', script)
        wrapper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(wrapper)

        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            directory = Path(tmp)
            alias = directory / 'path-alias'
            alias.symlink_to(directory, target_is_directory=True)
            installed = alias / 'installed-skill'
            (installed / 'assets').mkdir(parents=True)
            (installed / 'assets/runtime.local.json').write_text(json.dumps({
                'repository': str(directory / 'old-repository'),
                'python': str(directory / 'old-repository/.venv/bin/python'),
            }), encoding='utf-8')
            wrapper.__file__ = str(installed / 'scripts/kw.py')

            target = alias / 'target-repository'
            cli = target / 'src/kuaishou_workflow/cli.py'
            cli.parent.mkdir(parents=True)
            cli.write_text('# executable seam fixture\n', encoding='utf-8')
            python = target / '.venv/bin/python'
            python.parent.mkdir(parents=True)
            python.touch()

            with patch.dict(os.environ, {'KW_REPO': str(target)}), \
                    patch.object(wrapper.subprocess, 'run', return_value=Mock(returncode=0)) as run:
                self.assertEqual(wrapper.main(['status']), 0)

            self.assertEqual(Path(run.call_args.args[0][0]).resolve(), python.resolve())
            self.assertNotEqual(Path(run.call_args.args[0][0]).resolve(),
                                (directory / 'old-repository/.venv/bin/python').resolve())

            with patch.dict(os.environ, {'KW_REPO': str(directory / 'old-repository')}), \
                    patch.object(wrapper.subprocess, 'run', return_value=Mock(returncode=0)) as run:
                self.assertEqual(wrapper.main(['--repo', str(target), 'status']), 0)

            self.assertEqual(Path(run.call_args.args[0][0]).resolve(), python.resolve())

    def test_wrapper_prefers_the_repository_virtual_environment(self):
        import importlib.util
        script = ROOT / 'skills/kuaishou-workflow/scripts/kw.py'
        spec = importlib.util.spec_from_file_location('kw_skill_wrapper', script)
        wrapper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(wrapper)
        self.assertTrue(hasattr(wrapper, 'engine_python'), '缺少仓库独立解释器选择')
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp)
            python = root / '.venv/bin/python'
            python.parent.mkdir(parents=True)
            python.touch()
            self.assertEqual(wrapper.engine_python(root), str(python))
