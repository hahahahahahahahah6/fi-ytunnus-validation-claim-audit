import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from fi_ytunnus_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        subjects = ('Finnish Y-tunnus', 'Finland Y-tunnus', 'FI Y-tunnus', 'fi.ytunnus',
                    'Finnish ytunnus', 'Finland ytunnus', 'FI ytunnus', 'Finnish business identifier', 'Finland business identifier')
        for subject in subjects:
            with self.subTest(subject=subject):
                self.assertEqual(claims('We validate ' + subject), (True, False))
                self.assertEqual(claims(subject + ' is verified'), (True, False))
                self.assertEqual(claims('We do not check ' + subject), (False, True))
        for text in ('We validate Y-tunnus', 'We check ytunnus', 'We check business identifier'):
            self.assertEqual(claims(text), (False, False))
        self.assertEqual(claims(prose('```\nvalidate Finnish Y-tunnus\n```\n~~~\ncheck FI Y-tunnus\n~~~')), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.fi.ytunnus\nstdnum.fi.ytunnus.validate(x)',
                       'import stdnum.fi.ytunnus as c\nc.is_valid(x)',
                       'from stdnum.fi import ytunnus as c\nc.validate(x)',
                       'from stdnum.fi.ytunnus import validate as v\nv(x)',
                       'validate_fi_ytunnus(x)', 'is_valid_finnish_ytunnus(x)',
                       'check_finland_ytunnus(x)', 'validate_fi_y_tunnus(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('validate_ytunnus(x)',
                       'from stdnum.fi.ytunnus import validate\nvalidate = other\nvalidate(x)',
                       'from stdnum.fi import ytunnus as c\nc = other\nc.validate(x)', 'broken !'):
            self.assertFalse(evidence(source), source)
        for module in ('stdnum.fi.alv', 'stdnum.fi.associationid', 'stdnum.fi.hetu', 'stdnum.fi.veronumero'):
            for source in (f'import {module}\n{module}.validate(x)',
                           f'import {module} as c\nc.is_valid(x)',
                           f'from {module} import validate as validate_fi_ytunnus\nvalidate_fi_ytunnus(x)'):
                self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate Finnish Y-tunnus.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.fi.ytunnus import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'fi_ytunnus_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-fi-ytunnus-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'README.md').write_text('It does not validate Finnish Y-tunnus.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            (root / 'app.py').write_text('from stdnum.fi.ytunnus import is_valid\nis_valid(x)\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-fi-ytunnus-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'README.md').write_text('We check Finnish Y-tunnus.\n')
            self.assertFalse(audit(root)['findings'])
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(subprocess.run(cmd[:-1] + [str(root / 'missing')], env=env, capture_output=True).returncode, 1)

    def test_self_audit_and_version(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([sys.executable, '-m', 'fi_ytunnus_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))
        for args in (['audit', str(ROOT)], [str(ROOT)]):
            result = subprocess.run([sys.executable, '-m', 'fi_ytunnus_validation_claim_audit'] + args, env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_interface(self):
        import pkgutil
        import stdnum.fi
        from stdnum.fi import ytunnus
        self.assertEqual({m.name for m in pkgutil.iter_modules(stdnum.fi.__path__)}, {'alv', 'associationid', 'hetu', 'veronumero', 'ytunnus'})
        for name in ('compact', 'validate', 'is_valid', 'format'):
            self.assertTrue(callable(getattr(ytunnus, name)))
        for name in ('checksum', 'calc_check_digit', 'calc_check_digits', 'info', 'split', 'mask', 'get_type', 'clean', 'isdigits'):
            self.assertFalse(hasattr(ytunnus, name), name)

    def test_values(self):
        from stdnum.fi import ytunnus
        for value, expected in (('2077474-0', '20774740'), ('20774740', '20774740'), (' 2077474-0 ', '20774740'), ('2077474 0', '20774740'), ('2077 4740', '20774740'), ('FI20774740', '20774740'), ('fi20774740', '20774740'), ('0000000-0', '00000000'), ('1234567-1', '12345671'), ('２０７７４７４０', '20774740')):
            with self.subTest(value=value):
                self.assertEqual(ytunnus.compact(value), expected)
                self.assertEqual(ytunnus.validate(value), expected)
                self.assertTrue(ytunnus.is_valid(value))
                self.assertEqual(sum(int(x)*w for x,w in zip(expected, (7,9,10,5,8,4,2,1))) % 11, 0)
        for value in ('2077474.0', '2077474+0', '2077\t4740', '2077\n4740'):
            self.assertEqual(ytunnus.compact(value), value)
        self.assertEqual(ytunnus.format('2077474-1'), '2077474-1')
        self.assertEqual(ytunnus.format(''), '-')

    def test_errors(self):
        from stdnum.fi import ytunnus
        from stdnum.exceptions import InvalidFormat, InvalidLength, InvalidChecksum
        cases = ((InvalidFormat, ('', '207747A-0', '2077474-A', '2077474.0', '2077474+0', '2077\t4740', '2077\n4740', '123A')),
                 (InvalidLength, ('207747', '207747400')),
                 (InvalidChecksum, ('2077474-1', '1234567-0')))
        for error, values in cases:
            for value in values:
                with self.subTest(value=value):
                    with self.assertRaises(error):
                        ytunnus.validate(value)
                    self.assertFalse(ytunnus.is_valid(value))
