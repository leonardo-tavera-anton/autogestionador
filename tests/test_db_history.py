import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

from src import db
from src.db import _historial_permite_filtrar
from src.scraper import parsear_tarjeta_resultado_filtro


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

    def test_green_fuvex_card_parses_fields_for_supabase(self):
        tarjeta = """
        FECHA FILTRO: 2026-12-15 14:20:35
        DNI: DNI 47250157
        NOMBRE: CLIENTE DE PRUEBA
        VALIDACIÓN: CORRECTO
        PRÉSTAMO MÁXIMO: 44,719
        ABONO NETO: 36,936.75
        CUOTA: 976.16
        PLAZO: 060
        DEUDA: 7,782.25
        """

        resultado = parsear_tarjeta_resultado_filtro(tarjeta)

        self.assertEqual(resultado["dni"], "47250157")
        self.assertEqual(resultado["monto"], 44719.0)
        self.assertEqual(resultado["cuota"], 976.16)
        self.assertEqual(resultado["deuda"], 7782.25)
        self.assertEqual(resultado["estado"], "aplica")
        self.assertEqual(resultado["resultado_historial"], 1)
        self.assertEqual(resultado["fecha"], date(2026, 12, 15))

    def test_red_fuvex_card_keeps_missing_financial_values_empty(self):
        tarjeta = """
        FECHA FILTRO: 2026-12-15 13:39:41
        DNI: 70545320
        VALIDACION: INCORRECTO
        OBS ERROR: NO PROCEDE
        DEUDA: 28,850.15
        """

        resultado = parsear_tarjeta_resultado_filtro(tarjeta)

        self.assertEqual(resultado["dni"], "70545320")
        self.assertIsNone(resultado["monto"])
        self.assertIsNone(resultado["cuota"])
        self.assertEqual(resultado["deuda"], 28850.15)
        self.assertEqual(resultado["estado"], "no aplica")
        self.assertEqual(resultado["resultado_historial"], 0)

    def test_fuvex_card_number_parser_handles_decimal_comma(self):
        tarjeta = """
        DNI: 47250157
        VALIDACION: CORRECTO
        PRESTAMO MAXIMO: 1.234,56
        CUOTA: 12,50
        DEUDA: 0
        """

        resultado = parsear_tarjeta_resultado_filtro(tarjeta)

        self.assertEqual(resultado["monto"], 1234.56)
        self.assertEqual(resultado["cuota"], 12.5)
        self.assertEqual(resultado["deuda"], 0.0)

    def test_fuvex_card_with_unrecognized_validation_is_not_saved(self):
        self.assertIsNone(
            parsear_tarjeta_resultado_filtro(
                "DNI: 47250157\nVALIDACION: PENDIENTE"
            )
        )

    def test_update_fuvex_result_merges_history_and_only_present_amounts(self):
        class FakeQuery:
            def __init__(self):
                self.payload = None
                self.executions = 0

            def select(self, *_args, **_kwargs):
                del _args, _kwargs
                return self

            def eq(self, *_args, **_kwargs):
                del _args, _kwargs
                return self

            def limit(self, *_args, **_kwargs):
                del _args, _kwargs
                return self

            def update(self, payload):
                self.payload = payload
                return self

            def execute(self):
                self.executions += 1
                if self.executions == 1:
                    return SimpleNamespace(
                        data=[{"historial": {"2026": {"Noviembre": 1}}}]
                    )
                return SimpleNamespace(data=[{"dni": "47250157"}])

        class FakeSupabase:
            def __init__(self):
                self.query = FakeQuery()

            def table(self, _table):
                del _table
                return self.query

        fake_supabase = FakeSupabase()
        resultado = {
            "dni": "47250157",
            "monto": None,
            "cuota": None,
            "deuda": 28850.15,
            "estado": "no aplica",
            "resultado_historial": 0,
            "fecha": date(2026, 12, 15),
        }

        with patch.object(db, "supabase", fake_supabase):
            db.actualizar_resultado_filtro("47250157", resultado)

        self.assertEqual(
            fake_supabase.query.payload,
            {
                "estado": "no aplica",
                "historial": {"2026": {"Noviembre": 1, "Diciembre": 0}},
                "deuda": 28850.15,
            },
        )


if __name__ == "__main__":
    unittest.main()
