import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

from src import db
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

    def test_pending_clients_without_valid_phone_are_not_returned(self):
        rows = [
            {"dni": "12345678", "nombre": "Sin número", "celular": None, "monto": 8000},
            {"dni": "23456789", "nombre": "Vacío", "celular": " ", "monto": 9000},
            {"dni": "34567890", "nombre": "Inválido", "celular": "12345", "monto": 10000},
            {"dni": "45678901", "nombre": "Válido", "celular": "987654321", "monto": 11000},
        ]

        class FakeQuery:
            def select(self, *_args, **_kwargs):
                del _args, _kwargs
                return self

            def gte(self, *_args, **_kwargs):
                del _args, _kwargs
                return self

            def lte(self, *_args, **_kwargs):
                del _args, _kwargs
                return self

            def order(self, *_args, **_kwargs):
                del _args, _kwargs
                return self

            def is_(self, *_args, **_kwargs):
                del _args, _kwargs
                return self

            def eq(self, *_args, **_kwargs):
                del _args, _kwargs
                return self

            def range(self, *_args, **_kwargs):
                del _args, _kwargs
                return self

            def execute(self):
                return SimpleNamespace(data=rows)

        class FakeSupabase:
            def table(self, _table):
                del _table
                return FakeQuery()

        with patch.object(db, "supabase", FakeSupabase()):
            clientes = db.obtener_pendientes(cantidad=10)

        self.assertEqual([cliente["dni"] for cliente in clientes], ["45678901"])
        self.assertEqual(clientes[0]["celular"], "987654321")

    def test_pending_clients_prioritize_green_history_over_amount(self):
        hoy = date.today()
        mes_verde = hoy.month - 1 or 12
        anio_verde = hoy.year if hoy.month > 1 else hoy.year - 1
        nombres_meses = (
            "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
            "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre",
            "Diciembre",
        )
        rows = [
            {
                "dni": "12345678",
                "nombre": "Mayor monto sin verde",
                "celular": "987654321",
                "monto": 20000,
                "historial": None,
            },
            {
                "dni": "23456789",
                "nombre": "Verde anterior",
                "celular": "987654321",
                "monto": 5000,
                "historial": {
                    str(anio_verde): {nombres_meses[mes_verde - 1]: 1}
                },
            },
        ]

        class FakeQuery:
            def select(self, *_args, **_kwargs):
                del _args, _kwargs
                return self

            def gte(self, *_args, **_kwargs):
                del _args, _kwargs
                return self

            def lte(self, *_args, **_kwargs):
                del _args, _kwargs
                return self

            def order(self, *_args, **_kwargs):
                del _args, _kwargs
                return self

            def is_(self, *_args, **_kwargs):
                del _args, _kwargs
                return self

            def eq(self, *_args, **_kwargs):
                del _args, _kwargs
                return self

            def range(self, *_args, **_kwargs):
                del _args, _kwargs
                return self

            def execute(self):
                return SimpleNamespace(data=rows)

        class FakeSupabase:
            def table(self, _table):
                del _table
                return FakeQuery()

        with patch.object(db, "supabase", FakeSupabase()):
            clientes = db.obtener_pendientes(cantidad=10)

        self.assertEqual(
            [cliente["dni"] for cliente in clientes],
            ["23456789", "12345678"],
        )


if __name__ == "__main__":
    unittest.main()
