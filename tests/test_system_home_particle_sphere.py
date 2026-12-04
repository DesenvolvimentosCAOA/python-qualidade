import unittest

from app import create_app


class SystemHomeParticleSphereTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config.update(TESTING=True)
        self.client = self.app.test_client()
        with self.client.session_transaction() as user_session:
            user_session["user_id"] = 1
            user_session["username"] = "0000000"
            user_session["perfil"] = "Administrador"

    def test_database_home_renders_interactive_particle_hero(self):
        response = self.client.get("/system/banco-dados")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"data-particle-sphere-hero", response.data)
        self.assertIn(b'id="database-particle-sphere"', response.data)
        self.assertIn(b"data-particle-sphere-webgl", response.data)
        self.assertIn(b'aria-hidden="true"', response.data)
        self.assertIn(b"js/system/particle_sphere.bundle.js", response.data)
        self.assertNotIn(b"js/system/particle_sphere.mjs", response.data)
        self.assertNotIn(b"img/system/Banco-Dados.png", response.data)

    def test_database_home_expands_only_its_main_surface(self):
        response = self.client.get("/system/banco-dados")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"database-particle-home-main", response.data)
        self.assertIn(b"database-particle-home-surface", response.data)

    def test_other_system_home_keeps_existing_static_artwork(self):
        response = self.client.get("/system/logistica")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(b"data-particle-sphere-hero", response.data)
        self.assertNotIn(b"data-particle-sphere-webgl", response.data)
        self.assertNotIn(b'id="database-particle-sphere"', response.data)
        self.assertNotIn(b"js/system/particle_sphere.bundle.js", response.data)
        self.assertIn(b"img/system/Logistica.png", response.data)

    def test_other_system_home_does_not_expand_main_surface(self):
        response = self.client.get("/system/logistica")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(b"database-particle-home-main", response.data)
        self.assertNotIn(b"database-particle-home-surface", response.data)


if __name__ == "__main__":
    unittest.main()
