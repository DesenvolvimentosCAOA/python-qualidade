import unittest
from datetime import timedelta
from unittest.mock import patch

from app import db_sqlite
from app.routes.usuarios import index as routes
from app.timezone_utils import brasilia_now
from tests.test_auth_hardening import AuthHardeningTest


class PasswordRequestQueueTest(unittest.TestCase):
    setUp = AuthHardeningTest.setUp
    connect = AuthHardeningTest.connect
    add_user = AuthHardeningTest.add_user

    def seed(self, count=1, status='PENDENTE'):
        user_id = self.add_user('1234567', 'Private-test-password')
        with self.connect() as conn:
            for number in range(count):
                conn.execute('INSERT INTO password_reset_requests (requester_user_id, requester_username, requester_name, requester_setor, protocol_code, requested_at, status) VALUES (?, ?, ?, ?, ?, ?, ?)',
                    (user_id, '1234567', 'Test Collaborator', 'QA', f'SEN-{number:04}', '2026-10-07T08:00:00-03:00', status))
        return user_id

    def test_summary_counts_entire_history_and_page_is_bounded(self):
        self.seed(351)
        result = db_sqlite.page_password_reset_requests(page=999, per_page=20)
        self.assertEqual(result['summary']['total'], 351)
        self.assertEqual(result['summary']['pending'], 351)
        self.assertEqual(result['page'], 18)
        self.assertEqual(len(result['items']), 11)
        first = db_sqlite.page_password_reset_requests(per_page=999)
        self.assertEqual(len(first['items']), 100)

    def test_search_and_status_do_not_change_global_summary(self):
        self.seed(2)
        with self.connect() as conn:
            conn.execute("UPDATE password_reset_requests SET status='NEGADO' WHERE protocol_code='SEN-0000'")
        result = db_sqlite.page_password_reset_requests(scope='closed', q='SEN-0000', status='NEGADO')
        self.assertEqual(result['total'], 1)
        self.assertEqual(result['summary']['total'], 2)
        self.assertEqual(db_sqlite.page_password_reset_requests(q="' OR 1=1 --")['total'], 0)

    def test_expired_link_does_not_block_new_request(self):
        user_id = self.seed(status='LINK_GERADO')
        with self.connect() as conn:
            conn.execute('UPDATE password_reset_requests SET reset_expires_at=?', ((brasilia_now() - timedelta(hours=1)).isoformat(),))
        self.assertIsNone(db_sqlite.get_open_password_reset_request_for_user(user_id))
        new = db_sqlite.create_password_reset_request(user_id, '1234567', 'Test', 'QA', 'basico', 'Forgot')
        self.assertEqual(new['status'], 'PENDENTE')

    def test_valid_link_still_prevents_duplicate_request(self):
        user_id = self.seed(status='LINK_GERADO')
        with self.connect() as conn:
            conn.execute('UPDATE password_reset_requests SET reset_expires_at=?', ((brasilia_now() + timedelta(hours=1)).isoformat(),))
        self.assertIsNotNone(db_sqlite.get_open_password_reset_request_for_user(user_id))

    def test_list_cache_and_consultation_permissions(self):
        self.seed()
        with self.app.test_request_context('/queue?scope=open'):
            with patch.object(routes, '_can_manage_password_reset_requests', side_effect=lambda require_interact=False: not require_interact):
                response = routes.usuarios_api_password_reset_requests.__wrapped__()
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertFalse(response.get_json()['can_manage'])
        self.assertEqual(response.get_json()['total'], 1)

    def test_access_denied_and_invalid_pagination(self):
        with self.app.test_request_context('/queue'):
            with patch.object(routes, '_can_manage_password_reset_requests', return_value=False):
                self.assertEqual(routes.usuarios_api_password_reset_requests.__wrapped__()[1], 403)
        with self.app.test_request_context('/queue?page=oops'):
            with patch.object(routes, '_can_manage_password_reset_requests', return_value=True):
                self.assertEqual(routes.usuarios_api_password_reset_requests.__wrapped__()[1], 400)


if __name__ == '__main__':
    unittest.main()
