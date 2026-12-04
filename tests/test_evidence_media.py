import unittest
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch

from flask import Flask, abort

from app.routes.sqe.reclamacoes import enviadas as sqe
from app.routes.logistica.reclamacoes import enviadas as logistica
from app.routes import mark_user_online


class EvidenceDeliveryTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parent
        self.video = self.root / f'media-test-{uuid4().hex}.mp4'
        self.html = self.video.with_suffix('.html')
        self.video.write_bytes(b'0123456789' * 100)
        self.html.write_text('<html>untrusted</html>', encoding='utf-8')
        self.addCleanup(self.video.unlink)
        self.addCleanup(self.html.unlink)
        self.app = Flask(__name__)
        self.app.secret_key = 'test-only'
        self.app.testing = True
        self.app.add_url_rule('/login', 'main.login', lambda: 'login')
        self.app.add_url_rule('/sqe/<source>/<int:rid>/<path:filename>', 'main.sq_reclamacoes_enviadas_evidence_file', sqe.sq_reclamacoes_enviadas_evidence_file)
        self.app.add_url_rule('/log/<source>/<int:rid>/<path:filename>', 'main.log_reclamacoes_enviadas_evidence_file', logistica.log_reclamacoes_enviadas_evidence_file)
        self.client = self.app.test_client()
        for module in (sqe, logistica):
            guard = patch.object(module, '_get_record_or_404', return_value={'bqr': 'TEST', 'tipo_id': 'TEST'})
            guard.start()
            self.addCleanup(guard.stop)
            folder = patch.object(module, '_resolve_evidence_target_dir', return_value=(str(self.root), 'TEST'))
            folder.start()
            self.addCleanup(folder.stop)
        with self.client.session_transaction() as session:
            session['user_id'] = 123

    def test_stream_range_head_and_private_cache(self):
        for prefix, module in (('sqe', sqe), ('log', logistica)):
            url = f'/{prefix}/atual/1/{self.video.name}'
            with self.client.get(url) as response:
                self.assertEqual(response.status_code, 200)
                self.assertEqual(len(response.data), 1000)
                etag = response.headers['ETag']
                self.assertIn('private', response.headers['Cache-Control'])
                self.assertIn('no-cache', response.headers['Cache-Control'])
                self.assertIn('Cookie', response.headers['Vary'])
                self.assertEqual(response.headers['X-Content-Type-Options'], 'nosniff')
            module._get_record_or_404.assert_called_with('atual', 1, initialize=False)
            with self.client.get(url, headers={'Range': 'bytes=10-19'}) as response:
                self.assertEqual(response.status_code, 206)
                self.assertEqual(response.data, b'0123456789')
                self.assertEqual(response.headers['Content-Range'], 'bytes 10-19/1000')
            with self.client.head(url) as response:
                self.assertEqual(response.data, b'')
                self.assertEqual(response.headers['Content-Length'], '1000')
            with self.client.get(url, headers={'If-None-Match': etag}) as response:
                self.assertEqual(response.status_code, 304)
            with self.client.get(url, headers={'Range': 'bytes=2000-3000'}) as response:
                self.assertEqual(response.status_code, 416)
        self.assertEqual(self.video.read_bytes(), b'0123456789' * 100)

    def test_unauthenticated_and_denied_requests_cannot_read_cached_media(self):
        url = f'/sqe/atual/1/{self.video.name}'
        with self.client.get(url) as response:
            etag = response.headers['ETag']
        with patch.object(sqe, '_get_record_or_404', side_effect=lambda *args, **kwargs: abort(403)):
            self.assertEqual(self.client.get(url, headers={'If-None-Match': etag}).status_code, 403)
        with self.client.session_transaction() as session:
            session.clear()
        sqe._get_record_or_404.reset_mock()
        self.assertEqual(self.client.get(url).status_code, 302)
        sqe._get_record_or_404.assert_not_called()

    def test_traversal_missing_and_active_content(self):
        for name in ('../secret.mp4', '..%5Csecret.mp4', 'missing.mp4'):
            self.assertEqual(self.client.get(f'/sqe/atual/1/{name}').status_code, 404)
        with self.client.get(f'/sqe/atual/1/{self.html.name}') as response:
            self.assertIn('attachment', response.headers['Content-Disposition'])
            self.assertIn('sandbox', response.headers['Content-Security-Policy'])

    def test_media_does_not_write_online_presence(self):
        with self.app.test_request_context(f'/sqe/atual/1/{self.video.name}'):
            from flask import session
            session.update(user_id=123, username='1234567')
            with patch('app.routes.usuarios.bd_usuarios.touch_online_user') as touch:
                mark_user_online()
                touch.assert_not_called()


if __name__ == '__main__':
    unittest.main()
