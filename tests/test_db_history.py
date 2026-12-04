import unittest
from datetime import date

from src.db import _historial_permite_filtrar


class HistorialClienteTests(unittest.TestCase):
    def test_red_in_current_month_is_not_filtered_again(self):
        historial = {"2026": {"Diciembre": 0}}

        self.assertFalse(
            _historial_permite_filtrar(historial, hoy=date(2026, 12, 4))
        )

    def test_red_in_previous_month_starts_three_month_wait(self):
        historial = {"2026": {"Noviembre": 0}}

        self.assertFalse(
            _historial_permite_filtrar(historial, hoy=date(2026, 12, 4))
        )

    def test_red_three_months_ago_allows_filter_again(self):
        historial = {"2026": {"Septiembre": 0}}

        self.assertTrue(
            _historial_permite_filtrar(historial, hoy=date(2026, 12, 4))
        )

    def test_current_month_green_is_not_filtered_again(self):
        historial = {"2026": {"Diciembre": 1}}

        self.assertFalse(
            _historial_permite_filtrar(historial, hoy=date(2026, 12, 4))
        )

    def test_recent_green_does_not_start_red_cooldown(self):
        historial = {"2026": {"Noviembre": 1}}

        self.assertTrue(
            _historial_permite_filtrar(historial, hoy=date(2026, 12, 4))
        )

    def test_json_text_and_accents_are_supported(self):
        historial = '{"2026":{"Setiembre":0,"Octubre":null}}'

        self.assertFalse(
            _historial_permite_filtrar(historial, hoy=date(2026, 10, 4))
        )

    def test_missing_history_allows_filter(self):
        self.assertTrue(_historial_permite_filtrar(None, hoy=date(2026, 12, 4)))

    def test_invalid_history_raises_clear_error(self):
        with self.assertRaisesRegex(ValueError, "mes inválido"):
            _historial_permite_filtrar(
                {"2026": {"Mes desconocido": 0}},
                hoy=date(2026, 12, 4),
            )


if __name__ == "__main__":
    unittest.main()
