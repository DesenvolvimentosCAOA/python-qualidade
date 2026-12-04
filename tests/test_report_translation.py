import unittest
from unittest.mock import patch
from app import report_translation as service


class ReportTranslationTest(unittest.TestCase):
    def setUp(self):
        service._cache.clear()
        service._blocked_until = 0

    def tearDown(self):
        self.setUp()

    def test_cache_reuses_successful_translation(self):
        with patch.object(service, '_request', return_value={
            'responseStatus': 200, 'responseData': {'translatedText': 'Defective part'},
        }) as request:
            self.assertEqual(service.translate('Peca defeituosa'), 'Defective part')
            self.assertEqual(service.translate('Peca defeituosa'), 'Defective part')
            request.assert_called_once()

    def test_unicode_segments_obey_byte_limit(self):
        text = 'Peça com não conformidade. ' * 100
        segments = list(service._segments(text.strip()))
        self.assertTrue(all(len(part.encode('utf-8')) <= 500 for part in segments))
        self.assertEqual(' '.join(segments), text.strip())
        self.assertTrue(all(len(part.encode('utf-8')) <= 500 for part in service._segments('ç' * 600)))

    def test_quota_stops_following_requests(self):
        with patch.object(service, '_request', return_value={'responseStatus': 429}) as request:
            with self.assertRaises(RuntimeError):
                service.translate('Primeiro texto')
            with self.assertRaises(RuntimeError):
                service.translate('Segundo texto')
            request.assert_called_once()
        self.assertFalse(service._cache)

    def test_invalid_response_is_not_cached(self):
        with patch.object(service, '_request', return_value={'responseStatus': 400}):
            with self.assertRaises(RuntimeError):
                service.translate('Teste')
        self.assertFalse(service._cache)

    def test_cadastro_and_reports_share_translation_cache(self):
        from app.routes.sqe.registros.cadastro import _translate_pt_to_en
        from app.routes.sqe.administrativo.relatorios import _translate_batch
        from app.routes.logistica.administrativo.relatorios import _translate_text_or_original
        from app.routes.banco_dados.tabelas import _translate_part_name_eng
        with patch.object(service, '_request', return_value={
            'responseStatus': 200, 'responseData': {'translatedText': 'Test part'},
        }) as request:
            self.assertEqual(_translate_pt_to_en('Peca teste'), 'Test part')
            self.assertEqual(_translate_batch(['Peca teste']), ['Test part'])
            self.assertEqual(_translate_text_or_original('Peca teste'), 'Test part')
            self.assertEqual(_translate_part_name_eng('Peca teste'), 'Test part')
            request.assert_called_once()
