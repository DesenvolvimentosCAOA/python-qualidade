import unittest
from pathlib import Path

from app import create_app


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class QappThemesTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config.update(TESTING=True)
        self.client = self.app.test_client()
        with self.client.session_transaction() as user_session:
            user_session["user_id"] = 1
            user_session["username"] = "0000000"
            user_session["perfil"] = "Administrador"

    def test_theme_picker_contains_game_themes(self):
        response = self.client.get("/select_system")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'data-theme="cyberpunk"', response.data)
        self.assertIn(b'data-theme="fallout"', response.data)
        self.assertIn(b'data-theme="steinsgate"', response.data)
        self.assertIn(b"Steins;Gate", response.data)

    def test_theme_script_accepts_steinsgate(self):
        script = (PROJECT_ROOT / "static" / "js" / "theme.js").read_text(encoding="utf-8")
        self.assertIn("'steinsgate'", script)
        self.assertIn("steinsgate:'Steins;Gate'", script)

    def test_theme_styles_cover_global_components(self):
        styles = (PROJECT_ROOT / "static" / "css" / "qapp_game_themes.css").read_text(encoding="utf-8")
        # O Fallout (terminal RobCo) vive em arquivo próprio, carregado depois dos outros temas.
        styles += (PROJECT_ROOT / "static" / "css" / "themes" / "fallout_terminal.css").read_text(encoding="utf-8")
        styles += (PROJECT_ROOT / "static" / "css" / "themes" / "cyberpunk_2077.css").read_text(encoding="utf-8")
        styles += (PROJECT_ROOT / "static" / "css" / "themes" / "steinsgate.css").read_text(encoding="utf-8")
        for theme in ("cyberpunk", "fallout", "steinsgate"):
            self.assertIn(f'html[data-theme="{theme}"]', styles)
        for component in (".qapp-navbar", "#tw-sidenav", ".card", ".btn", ".table"):
            self.assertIn(component, styles)

    def test_chart_palette_supports_new_theme(self):
        script = (PROJECT_ROOT / "static" / "js" / "dashboards" / "sqe" / "controle_atividades.js").read_text(encoding="utf-8")
        self.assertIn("theme === 'steinsgate'", script)
        self.assertIn("barPrimary: '#fcee0a'", script)

    def test_composite_search_inputs_are_not_double_enhanced(self):
        script = (PROJECT_ROOT / "static" / "js" / "daisy_auto_enhance.js").read_text(encoding="utf-8")
        self.assertIn('parent.closest(".input, .sidebar-search, [data-daisy-input-shell]")', script)
        self.assertIn('el.classList.remove("input", "input-bordered")', script)

    def test_sgq_master_rows_have_theme_hooks(self):
        script = (PROJECT_ROOT / "static" / "js" / "banco_dados" / "impacto_dados_sgq.js").read_text(encoding="utf-8")
        self.assertIn("impacto-row-concluido", script)
        self.assertIn("impacto-row-nao-avaliado", script)

    def test_fallout_theme_has_single_stylesheet_source_and_terminal_status(self):
        base_template = (PROJECT_ROOT / "templates" / "base.html").read_text(encoding="utf-8")
        base_script = (PROJECT_ROOT / "static" / "js" / "base.js").read_text(encoding="utf-8")
        styles = (PROJECT_ROOT / "static" / "css" / "themes" / "fallout_terminal.css").read_text(encoding="utf-8")
        self.assertNotIn("--fallout-bg:", base_template)
        self.assertIn("--fallout-bg:", styles)
        self.assertIn("robco-statusline", base_script)
        self.assertIn("STATUS: ONLINE", base_script)

    def test_fallout_styles_cover_fixed_surface_pages_and_accessibility(self):
        styles = (PROJECT_ROOT / "static" / "css" / "themes" / "fallout_terminal.css").read_text(encoding="utf-8")
        for component in (
            ".job-process-page",
            ".access-page",
            ".lotes-page",
            ".model-lotes-page",
            ".forecast-kpi",
            ".detection-engine",
            ".maritime-search__control",
        ):
            self.assertIn(component, styles)
        self.assertIn("prefers-reduced-motion:reduce", styles)
        self.assertIn("prefers-contrast:more", styles)

    def test_fallout_chart_theme_is_applied_to_all_chart_modules(self):
        helper = (PROJECT_ROOT / "static" / "js" / "qapp_chart_theme.js").read_text(encoding="utf-8")
        self.assertIn("window.QAPPChartTheme", helper)
        self.assertIn("semanticColor", helper)
        chart_modules = (
            "static/js/dashboards/sqe/amostrais_kpis.js",
            "static/js/dashboards/sqe/acompanhamento_relatorios.js",
            "static/js/dashboards/kpis/parada_linha.js",
            "static/js/dashboards/kpis/impacto_manufatura.js",
            "static/js/dashboards/sqe/estoque.js",
        )
        for relative_path in chart_modules:
            script = (PROJECT_ROOT / relative_path).read_text(encoding="utf-8")
            self.assertIn("QAPPChartTheme", script, relative_path)
        forecast = (PROJECT_ROOT / "static/js/testes_dev/kpi_previsao.js").read_text(encoding="utf-8")
        self.assertIn("falloutChartPalette", forecast)

    def test_theme_change_event_refreshes_dynamic_visuals(self):
        theme_script = (PROJECT_ROOT / "static" / "js" / "theme.js").read_text(encoding="utf-8")
        self.assertIn("qapp:themechange", theme_script)
        for relative_path in (
            "static/js/dashboards/sqe/controle_melhorias.js",
            "static/js/dashboards/sqe/amostrais_kpis.js",
            "static/js/dashboards/sqe/estoque.js",
            "static/js/testes_dev/kpi_previsao.js",
        ):
            script = (PROJECT_ROOT / relative_path).read_text(encoding="utf-8")
            self.assertIn("qapp:themechange", script, relative_path)


if __name__ == "__main__":
    unittest.main()
