import base64
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

import backend.license.client as license_client
import backend.license.verifier as verifier
from backend.license.features import (
    FULL_ACCESS_KEY,
    FULL_ACCESS_LABEL,
    features_for_page,
    features_for_path,
)
from backend.license.fingerprint import get_hardware_fingerprint
from backend.license.service import LicenseService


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
        # 整体授权：feature_config 分项开关不再参与客户端判定，这里保留旧结构验证兼容性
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

    def test_valid_signature_and_payload_fields(self):
        payload = verifier.verify_license_file(sign_text(make_inner(), self.key), public_key_path=self.pub)
        self.assertEqual(payload.license_key, 'LK-TEST')
        self.assertEqual(payload.hardware_fingerprint, get_hardware_fingerprint())
        self.assertIn('*', payload.to_public_dict()['authorization_code'])

    def test_legacy_feature_switches_still_parseable(self):
        payload = verifier.verify_license_file(sign_text(make_inner(), self.key), public_key_path=self.pub)
        # verifier 保留解析能力，但客户端整体授权判定不再读取这些开关
        self.assertTrue(payload.feature_enabled('original_commentary'))
        self.assertFalse(payload.feature_enabled('remix_mode'))
        self.assertTrue(payload.feature_enabled('ai_voiceover'))

    def test_empty_feature_config_accepted(self):
        inner = make_inner(feature_config={}, feature_expires_at={})
        payload = verifier.verify_license_file(sign_text(inner, self.key), public_key_path=self.pub)
        self.assertEqual(payload.feature_config, {})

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
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048, backend=default_backend())
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.pub = Path(temp.name) / 'rsa_public_key.pem'
        self.pub.write_bytes(self.key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ))
        payload = self.make_payload()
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

    def make_payload(self, **overrides):
        return verifier.verify_license_file(
            sign_text(make_inner(**overrides), self.key), public_key_path=self.pub
        )

    def set_online(self, online, reason):
        self.service._online_ok = online
        self.service._reason = reason

    def test_offline_locks_all_protected_endpoints(self):
        for path in ('/api/commentary/analyze', '/api/remix/start', '/api/voiceover/generate',
                     '/api/advanced/highlight/select', '/api/voiceover/preview'):
            verdict = self.service.check_path(path)
            self.assertFalse(verdict['allowed'], path)
            self.assertEqual(verdict['reason'], 'network_unreachable', path)
            self.assertEqual(verdict['feature'], FULL_ACCESS_KEY, path)
            self.assertEqual(verdict['feature_label'], FULL_ACCESS_LABEL, path)
            self.assertEqual(verdict['required_features'], [FULL_ACCESS_KEY], path)
            self.assertTrue(verdict['message'], path)

    def test_online_allows_all_protected_endpoints(self):
        self.set_online(True, 'ok')
        for path in ('/api/commentary/analyze', '/api/remix/start', '/api/voiceover/generate',
                     '/api/voiceover/preview', '/api/advanced/highlight/select',
                     '/api/advanced/highlight-extract', '/api/advanced/export', '/api/ai/smart-clip',
                     '/commentary', '/remix', '/voiceover', '/voice_config'):
            verdict = self.service.check_path(path)
            self.assertTrue(verdict['allowed'], path)
            self.assertEqual(verdict['feature'], FULL_ACCESS_KEY, path)
            self.assertEqual(verdict['reason'], 'ok', path)

    def test_online_ignores_feature_config_switches(self):
        # 旧授权码带三功能开关：remix_mode=false 也不能再锁住混剪
        self.set_online(True, 'ok')
        self.assertTrue(self.service.check_path('/api/remix/start')['allowed'])
        self.assertTrue(self.service.check_path('/remix')['allowed'])
        # 全 false 或空 feature_config 的新码同样整体放行
        self.service._payload = self.make_payload(feature_config={}, feature_expires_at={})
        self.assertTrue(self.service.check_path('/api/commentary/analyze')['allowed'])
        self.service._payload = self.make_payload(
            feature_config={'original_commentary': False, 'remix_mode': False, 'ai_voiceover': False},
            feature_expires_at={},
        )
        self.assertTrue(self.service.check_path('/api/remix/start')['allowed'])
        self.assertTrue(self.service.check_path('/api/voiceover/generate')['allowed'])

    def test_public_and_unmapped_paths_allowed(self):
        for path in ('/api/license/status', '/api/health', '/api/config/ai', '/api/projects/list', '/settings', '/editor'):
            self.assertTrue(self.service.check_path(path)['allowed'], path)

    def test_losing_heartbeat_relocks_and_recovery_unlocks(self):
        self.set_online(True, 'ok')
        self.assertTrue(self.service.check_path('/api/commentary/analyze')['allowed'])
        self.set_online(False, 'network_unreachable')
        self.assertFalse(self.service.check_path('/api/commentary/analyze')['allowed'])
        self.set_online(True, 'ok')
        self.assertTrue(self.service.check_path('/api/remix/start')['allowed'])

    def test_disabled_switch_allows_everything(self):
        off = LicenseService()
        off.configure({'enabled': False}, software_version='3.4.11')
        self.assertTrue(off.check_path('/api/remix/start')['allowed'])
        self.assertTrue(off.is_feature_enabled(FULL_ACCESS_KEY))
        state = off.public_state()
        self.assertTrue(state['unlocked'])
        self.assertFalse(state['locked'])

    def test_not_activated_reports_reason(self):
        fresh = LicenseService()
        fresh.configure({'enabled': True, 'server_url': 'http://127.0.0.1:1'}, software_version='3.4.11')
        fresh._payload = None
        fresh._activated = False
        fresh._online_ok = False
        fresh._reason = 'not_activated'
        verdict = fresh.check_path('/api/remix/start')
        self.assertFalse(verdict['allowed'])
        self.assertEqual(verdict['feature'], FULL_ACCESS_KEY)
        self.assertEqual(verdict['reason'], 'not_activated')
        self.assertIn('激活', verdict['message'])

    def test_is_feature_enabled_reflects_whole_state(self):
        self.assertFalse(self.service.is_feature_enabled(FULL_ACCESS_KEY))
        self.set_online(True, 'ok')
        self.assertTrue(self.service.is_feature_enabled(FULL_ACCESS_KEY))
        # 兼容调用：任何功能键都只看整体授权状态
        self.assertTrue(self.service.is_feature_enabled('remix_mode'))

    def test_public_state_shape(self):
        state = self.service.public_state()
        self.assertTrue(state['activated'])
        self.assertFalse(state['online'])
        self.assertTrue(state['locked'])
        self.assertFalse(state['unlocked'])
        self.assertTrue(state['require_online'])
        self.assertEqual(state['feature'], FULL_ACCESS_KEY)
        self.assertEqual(state['label'], FULL_ACCESS_LABEL)
        self.assertTrue(state['description'])
        self.assertNotIn('features', state)
        for route in ('/commentary', '/remix', '/voiceover', '/voice_config'):
            self.assertEqual(tuple(state['page_routes'][route]), (FULL_ACCESS_KEY,), route)

    def test_public_state_unlocked_after_online(self):
        self.set_online(True, 'ok')
        state = self.service.public_state()
        self.assertTrue(state['unlocked'])
        self.assertFalse(state['locked'])
        self.assertEqual(state['reason'], 'ok')
        self.assertEqual(state['message'], '')

    def test_local_status_recheck_keeps_online_unlock(self):
        text = sign_text(make_inner(), self.key)
        with mock.patch('backend.license.service.store.read_license_text', return_value=text), \
             mock.patch('backend.license.service.verify_license_file',
                        lambda t: verifier.verify_license_file(t, public_key_path=self.pub)):
            self.set_online(True, 'ok')
            self.service.verify_local()
            self.assertTrue(self.service.check_path('/api/remix/start')['allowed'])
            self.assertTrue(self.service.public_state()['online'])
            self.assertTrue(self.service.public_state()['unlocked'])

    def test_status_heartbeat_on_startup_unlocks_and_respects_interval(self):
        text = sign_text(make_inner(), self.key)
        response = license_client.ServerResponse(
            ok=True, code='000000', data={'heartbeat_interval': 300, 'status': 'active'})
        with mock.patch('backend.license.service.store.read_license_text', return_value=text), \
             mock.patch('backend.license.service.verify_license_file',
                        lambda t: verifier.verify_license_file(t, public_key_path=self.pub)), \
             mock.patch.object(license_client, 'heartbeat', return_value=response) as heartbeat:
            self.service._last_heartbeat_at = 0
            state = self.service.status().state
            self.assertTrue(state['unlocked'])
            self.assertEqual(heartbeat.call_count, 1)
            state = self.service.status().state
            self.assertTrue(state['unlocked'])
            self.assertEqual(heartbeat.call_count, 1)


class FeatureMapTests(unittest.TestCase):
    def test_former_commentary_endpoints_are_protected(self):
        for path in ('/api/commentary/analyze', '/api/advanced/script-doctor/diagnose',
                     '/api/advanced/script-purify', '/api/advanced/narration-styles',
                     '/api/advanced/aigc/process', '/api/advanced/stream/llm',
                     '/api/advanced/highlight-extract', '/api/advanced/av-force-sync'):
            self.assertEqual(features_for_path(path), (FULL_ACCESS_KEY,), path)

    def test_former_remix_endpoints_are_protected(self):
        for path in ('/api/remix/start', '/api/advanced/curated-remake/match', '/api/advanced/ai-dedup/plan',
                     '/api/advanced/coverage-audit', '/api/advanced/force-align', '/api/advanced/highlight/select'):
            self.assertEqual(features_for_path(path), (FULL_ACCESS_KEY,), path)

    def test_former_voiceover_endpoints_are_protected(self):
        for path in ('/api/voiceover/generate', '/api/voiceover/batch-generate', '/api/voiceover/create',
                     '/api/voiceover/generate-and-download', '/api/voiceover/preview', '/api/voiceover/unknown-action',
                     '/api/advanced/tts/synthesize', '/api/advanced/stream/tts', '/api/ai/tts', '/api/ai/voiceover',
                     '/api/local-voice-clone/upload-train', '/api/local-voice-clone/generate'):
            self.assertEqual(features_for_path(path), (FULL_ACCESS_KEY,), path)

    def test_shared_and_export_endpoints_are_protected(self):
        for path in ('/api/advanced/export', '/api/advanced/highlight', '/api/advanced/script-match',
                     '/api/ai/smart-clip'):
            self.assertEqual(features_for_path(path), (FULL_ACCESS_KEY,), path)

    def test_highlight_prefixes_both_protected(self):
        self.assertEqual(features_for_path('/api/advanced/highlight/select'), (FULL_ACCESS_KEY,))
        self.assertEqual(features_for_path('/api/advanced/highlight-extract'), (FULL_ACCESS_KEY,))

    def test_public_and_undeclared_endpoints_unprotected(self):
        for path in ('/api/health', '/api/license/status', '/api/license/activate', '/api/config/ai',
                     '/api/settings', '/api/advanced/checkpoint/resume', '/api/ai/asr',
                     '/api/local-voice-clone/health', '/api/projects/list', '/api/video/info'):
            self.assertEqual(features_for_path(path), (), path)

    def test_page_routes(self):
        self.assertEqual(features_for_page('/commentary'), (FULL_ACCESS_KEY,))
        self.assertEqual(features_for_page('remix/'), (FULL_ACCESS_KEY,))
        self.assertEqual(features_for_page('/voiceover'), (FULL_ACCESS_KEY,))
        self.assertEqual(features_for_page('/voice_config'), (FULL_ACCESS_KEY,))
        self.assertEqual(features_for_page('/editor'), ())


if __name__ == '__main__':
    unittest.main()
