import base64
import json
import tempfile
import time
import unittest
from pathlib import Path

from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

import backend.license.verifier as verifier
from backend.license.features import features_for_page, features_for_path
from backend.license.fingerprint import get_hardware_fingerprint
from backend.license.service import LicenseService

FEATURES = ('ai_voiceover', 'original_commentary', 'remix_mode')


def make_inner(**overrides):
    future = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() + 86400 * 30))
    payload = {
        'license_key': 'LK-TEST',
        'product_code': 'HEIHU_AUTOCUT',
        'hardware_fingerprint': get_hardware_fingerprint(),
        'status': 'active',
        'is_permanent': False,
        'expires_at': future,
        'config_updated_at': future,
        'generated_at': '2026-01-01T00:00:00Z',
        'authorization_code': 'ABCD1234EFGH5678',
        'card_type_name': '标准版',
        'feature_config': {'original_commentary': True, 'remix_mode': False, 'ai_voiceover': True},
        'feature_expires_at': {'original_commentary': future, 'ai_voiceover': '9999-12-31T23:59:59Z'},
    }
    payload.update(overrides)
    return json.dumps(payload, ensure_ascii=False)


def sign_text(inner, key):
    signature = key.sign(
        inner.encode('utf-8'),
        padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=verifier.SALT_LENGTH),
        hashes.SHA256(),
    )
    outer = {
        'data': inner,
        'signature': base64.b64encode(signature).decode(),
        'algorithm': verifier.ALGORITHM,
    }
    return base64.b64encode(json.dumps(outer, ensure_ascii=False).encode('utf-8')).decode()


class VerifierTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048, backend=default_backend())
        self.pub = Path(temp.name) / 'rsa_public_key.pem'
        self.pub.write_bytes(self.key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ))

    def test_valid_signature_and_features(self):
        payload = verifier.verify_license_file(sign_text(make_inner(), self.key), public_key_path=self.pub)
        self.assertEqual(payload.license_key, 'LK-TEST')
        self.assertTrue(payload.feature_enabled('original_commentary'))
        self.assertFalse(payload.feature_enabled('remix_mode'))
        self.assertTrue(payload.feature_enabled('ai_voiceover'))
        self.assertEqual(payload.hardware_fingerprint, get_hardware_fingerprint())
        self.assertIn('*', payload.to_public_dict()['authorization_code'])

    def test_missing_feature_key_is_not_entitled(self):
        inner = make_inner(feature_config={'original_commentary': True}, feature_expires_at={})
        payload = verifier.verify_license_file(sign_text(inner, self.key), public_key_path=self.pub)
        self.assertFalse(payload.feature_enabled('remix_mode'))

    def test_tampered_payload_rejected(self):
        text = sign_text(make_inner(), self.key)
        outer = json.loads(base64.b64decode(text).decode('utf-8'))
        outer['data'] = outer['data'].replace('"remix_mode": false', '"remix_mode": true')
        self.assertIn('"remix_mode": true', outer['data'])
        tampered = base64.b64encode(json.dumps(outer, ensure_ascii=False).encode('utf-8')).decode()
        with self.assertRaises(verifier.LicenseVerifyError):
            verifier.verify_license_file(tampered, public_key_path=self.pub)

    def test_algorithm_swap_rejected(self):
        outer = json.loads(base64.b64decode(sign_text(make_inner(), self.key)).decode('utf-8'))
        outer['algorithm'] = 'RSA-SHA256'
        text = base64.b64encode(json.dumps(outer).encode('utf-8')).decode()
        with self.assertRaises(verifier.LicenseVerifyError):
            verifier.verify_license_file(text, public_key_path=self.pub)

    def test_foreign_key_and_garbage_rejected(self):
        other = rsa.generate_private_key(public_exponent=65537, key_size=2048, backend=default_backend())
        with self.assertRaises(verifier.LicenseVerifyError):
            verifier.verify_license_file(sign_text(make_inner(), other), public_key_path=self.pub)
        with self.assertRaises(verifier.LicenseVerifyError):
            verifier.verify_license_file('not-base64-at-all!!!', public_key_path=self.pub)


class ServiceGuardTests(unittest.TestCase):
    def setUp(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048, backend=default_backend())
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        pub = Path(temp.name) / 'rsa_public_key.pem'
        pub.write_bytes(key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ))
        payload = verifier.verify_license_file(sign_text(make_inner(), key), public_key_path=pub)
        self.service = LicenseService()
        self.service.configure({
            'enabled': True,
            'server_url': 'http://127.0.0.1:1',
            'product_code': 'HEIHU_AUTOCUT',
            'require_online': True,
            'heartbeat_interval': 300,
            'timeout': 2,
        }, software_version='3.4.11')
        self.service._payload = payload
        self.service._activated = True
        self.set_online(False, 'network_unreachable')

    def tearDown(self):
        self.service.stop_heartbeat()

    def set_online(self, online, reason):
        self.service._online_ok = online
        self.service._reason = reason
        self.service._rebuild_features()

    def test_offline_locks_entitled_feature(self):
        verdict = self.service.check_path('/api/commentary/analyze')
        self.assertFalse(verdict['allowed'])
        self.assertEqual(verdict['reason'], 'network_unreachable')
        self.assertEqual(verdict['feature'], 'original_commentary')

    def test_not_entitled_feature_reports_its_own_reason(self):
        verdict = self.service.check_path('/api/remix/start')
        self.assertFalse(verdict['allowed'])
        self.assertEqual(verdict['feature'], 'remix_mode')
        self.assertEqual(verdict['reason'], 'feature_not_entitled')
        self.assertIn('未包含', verdict['message'])

    def test_public_and_unmapped_paths_allowed(self):
        for path in ('/api/license/status', '/api/health', '/api/config/ai', '/api/projects/list', '/settings'):
            self.assertTrue(self.service.check_path(path)['allowed'], path)

    def test_online_allows_entitled_and_shared_only(self):
        self.set_online(True, 'ok')
        self.assertTrue(self.service.check_path('/api/commentary/analyze')['allowed'])
        self.assertTrue(self.service.check_path('/api/voiceover/generate')['allowed'])
        self.assertTrue(self.service.check_path('/api/voiceover/preview')['allowed'])
        self.assertFalse(self.service.check_path('/api/remix/start')['allowed'])
        self.assertFalse(self.service.check_path('/remix')['allowed'])

    def test_losing_heartbeat_relocks(self):
        self.set_online(True, 'ok')
        self.assertTrue(self.service.check_path('/api/commentary/analyze')['allowed'])
        self.set_online(False, 'network_unreachable')
        self.assertFalse(self.service.check_path('/api/commentary/analyze')['allowed'])

    def test_shared_endpoint_declares_any_feature(self):
        verdict = self.service.check_path('/api/voiceover/preview')
        self.assertEqual(set(verdict['required_features']), {'original_commentary', 'ai_voiceover'})

    def test_disabled_switch_allows_everything(self):
        off = LicenseService()
        off.configure({'enabled': False}, software_version='3.4.11')
        self.assertTrue(off.check_path('/api/remix/start')['allowed'])

    def test_public_state_shape(self):
        state = self.service.public_state()
        self.assertTrue(state['activated'])
        self.assertFalse(state['online'])
        self.assertTrue(state['locked'])
        self.assertTrue(state['require_online'])
        self.assertEqual(sorted(state['features']), list(FEATURES))
        self.assertEqual(tuple(state['page_routes']['/commentary']), ('original_commentary',))


class FeatureMapTests(unittest.TestCase):
    def test_commentary_endpoints(self):
        for path in ('/api/commentary/analyze', '/api/advanced/script-doctor/diagnose',
                     '/api/advanced/script-purify', '/api/advanced/narration-styles',
                     '/api/advanced/aigc/process', '/api/advanced/stream/llm',
                     '/api/advanced/highlight-extract', '/api/advanced/av-force-sync'):
            self.assertEqual(features_for_path(path), ('original_commentary',), path)

    def test_remix_endpoints(self):
        for path in ('/api/remix/start', '/api/advanced/curated-remake/match', '/api/advanced/ai-dedup/plan',
                     '/api/advanced/coverage-audit', '/api/advanced/force-align', '/api/advanced/highlight/select'):
            self.assertEqual(features_for_path(path), ('remix_mode',), path)

    def test_voiceover_endpoints(self):
        for path in ('/api/voiceover/generate', '/api/voiceover/batch-generate', '/api/voiceover/create',
                     '/api/voiceover/generate-and-download', '/api/advanced/tts/synthesize',
                     '/api/advanced/stream/tts', '/api/ai/tts', '/api/local-voice-clone/upload-train'):
            self.assertEqual(features_for_path(path), ('ai_voiceover',), path)

    def test_longest_prefix_wins_over_shared_fallback(self):
        self.assertEqual(features_for_path('/api/voiceover/generate'), ('ai_voiceover',))
        self.assertEqual(set(features_for_path('/api/voiceover/preview')),
                         {'original_commentary', 'ai_voiceover'})
        self.assertEqual(set(features_for_path('/api/voiceover/unknown-action')),
                         {'original_commentary', 'ai_voiceover'})

    def test_highlight_prefixes_are_not_confused(self):
        self.assertEqual(features_for_path('/api/advanced/highlight/select'), ('remix_mode',))
        self.assertEqual(features_for_path('/api/advanced/highlight-extract'), ('original_commentary',))

    def test_public_and_undeclared_endpoints_unprotected(self):
        for path in ('/api/health', '/api/license/status', '/api/config/ai', '/api/settings',
                     '/api/advanced/checkpoint/resume', '/api/ai/asr', '/api/local-voice-clone/health',
                     '/api/projects/list', '/api/video/info'):
            self.assertEqual(features_for_path(path), (), path)

    def test_page_routes(self):
        self.assertEqual(features_for_page('/commentary'), ('original_commentary',))
        self.assertEqual(features_for_page('remix/'), ('remix_mode',))
        self.assertEqual(features_for_page('/voiceover'), ('ai_voiceover',))
        self.assertEqual(features_for_page('/voice_config'), ('ai_voiceover',))
        self.assertEqual(features_for_page('/editor'), ())


if __name__ == '__main__':
    unittest.main()
