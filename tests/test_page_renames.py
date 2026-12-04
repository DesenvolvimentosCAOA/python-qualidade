import atexit
import shutil
import tempfile
import unittest
from pathlib import Path

from app import db_sqlite

# Importar app.routes executa ensure_schema de alguns módulos: aponta os binds para uma
# pasta temporária antes, para este teste nunca abrir dbfiles/.
_REAL_DB_ROOT = str((Path(__file__).resolve().parents[1] / 'dbfiles').resolve()).lower()
if any(str(Path(path).resolve()).lower().startswith(_REAL_DB_ROOT) for path in db_sqlite._BINDS.values()):
    _TMP_DIR = Path(tempfile.mkdtemp(prefix='qapp_test_page_renames_'))
    for _bind in list(db_sqlite._BINDS):
        db_sqlite._BINDS[_bind] = str(_TMP_DIR / _bind / 'app.db')
    atexit.register(shutil.rmtree, _TMP_DIR, True)

from app import nav  # noqa: E402
from app.access_control import user_can_access  # noqa: E402
from app.routes.usuarios import bd_usuarios  # noqa: E402


def _perms(items):
    return {
        (item['sistema'], item['menu'], item['pagina']): {
            'visualizar': bool(item['visualizar']), 'interagir': bool(item['interagir']),
        }
        for item in items
    }


class PageRenamesTest(unittest.TestCase):
    def test_renamed_pages_exist_in_navigation_and_old_names_do_not(self):
        for (sistema, menu, old_name), new_name in bd_usuarios.PAGE_RENAMES.items():
            with self.subTest(old=old_name, new=new_name):
                section = next(sec for sec in nav.NAV_CONFIG[sistema] if sec['title'] == menu)
                texts = [item['text'] for item in section['items']]
                self.assertIn(new_name, texts)
                self.assertNotIn(old_name, texts)
                endpoint = next(item['endpoint'] for item in section['items'] if item['text'] == new_name)
                self.assertEqual(nav.ENDPOINT_ACCESS[endpoint]['pagina'], new_name)

    def test_saved_permission_with_old_name_grants_the_renamed_page(self):
        items = bd_usuarios._canonical_access_items([
            {'sistema': 'sqe', 'menu': 'Registros', 'pagina': 'Cadastro', 'visualizar': 1, 'interagir': 1},
            {'sistema': 'sqe', 'menu': 'Sub-Partes', 'pagina': 'Cadastro', 'visualizar': 1, 'interagir': 0},
        ])
        perms = _perms(items)
        profile = {'is_admin': False}
        self.assertTrue(user_can_access(profile, perms, 'sqe', 'Registros', 'Cadastro - Atividades', True))
        # Outra página "Cadastro" (Sub-Partes) não é afetada pelo alias.
        self.assertTrue(user_can_access(profile, perms, 'sqe', 'Sub-Partes', 'Cadastro', False))
        self.assertFalse(user_can_access(profile, perms, 'sqe', 'Sub-Partes', 'Cadastro', True))

    def test_old_and_new_rows_are_merged_with_or(self):
        items = bd_usuarios._canonical_access_items([
            {'sistema': 'sqe', 'menu': 'Registros', 'pagina': 'Cadastro', 'visualizar': 1, 'interagir': 0},
            {'sistema': 'sqe', 'menu': 'Registros', 'pagina': 'Cadastro - Atividades', 'visualizar': 0, 'interagir': 1},
        ])
        self.assertEqual(items, [{
            'sistema': 'sqe', 'menu': 'Registros', 'pagina': 'Cadastro - Atividades', 'visualizar': 1, 'interagir': 1,
        }])


if __name__ == '__main__':
    unittest.main()
