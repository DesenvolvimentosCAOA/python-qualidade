import ssl
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import URLError

from app import report_translation as service


class TranslationTlsTest(unittest.TestCase):
    def error(self, code, message):
        error = ssl.SSLCertVerificationError(message)
        error.verify_code = code
        error.verify_message = message
        return URLError(error)

    def response(self):
        response = MagicMock()
        response.read.return_value = b'{"responseStatus":200,"responseData":{"translatedText":"Translation test"}}'
        return response

    def test_legacy_ca_retry_preserves_certificate_and_hostname_validation(self):
        error = self.error(89, 'Basic Constraints of CA cert not marked critical')
        with patch.object(service, 'urlopen', side_effect=[error, self.response()]) as request:
            self.assertEqual(service._request('https://api.mymemory.translated.net/get')['responseData']['translatedText'], 'Translation test')
            context = request.call_args.kwargs['context']
            self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
            self.assertTrue(context.check_hostname)
            self.assertFalse(context.verify_flags & ssl.VERIFY_X509_STRICT)
            self.assertEqual(request.call_count, 2)

    def test_other_certificate_errors_are_not_retried(self):
        for code, message in [(10, 'certificate has expired'), (62, 'hostname mismatch'), (20, 'unable to get local issuer certificate')]:
            with self.subTest(code=code):
                error = self.error(code, message)
                with patch.object(service, 'urlopen', side_effect=error) as request:
                    with self.assertRaises(URLError):
                        service._request('https://api.mymemory.translated.net/get')
                    self.assertEqual(request.call_count, 1)

    def test_valid_connection_does_not_use_compatibility_context(self):
        with patch.object(service, 'urlopen', return_value=self.response()) as request:
            self.assertEqual(service._request('https://api.mymemory.translated.net/get')['responseData']['translatedText'], 'Translation test')
            self.assertNotIn('context', request.call_args.kwargs)
            self.assertEqual(request.call_count, 1)
