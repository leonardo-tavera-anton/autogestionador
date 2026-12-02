import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import accounts


class MemoryKeyring:
    def __init__(self):
        self.values = {}

    def set_password(self, service, username, password):
        self.values[(service, username)] = password

    def get_password(self, service, username):
        return self.values.get((service, username))

    def delete_password(self, service, username):
        del self.values[(service, username)]


class AccountStorageTests(unittest.TestCase):
    def test_password_and_fuvex_user_are_not_written_to_account_index(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            index_path = Path(temporary_directory) / "accounts.json"
            keyring = MemoryKeyring()
            with (
                patch.object(accounts, "ACCOUNT_INDEX_PATH", index_path),
                patch.object(accounts, "_keyring_seguro", return_value=keyring),
            ):
                profile = accounts.guardar_cuenta(
                    "Cuenta principal",
                    "12345678",
                    "private-password",
                    "main@example.com",
                )

                index = index_path.read_text(encoding="utf-8")
                self.assertNotIn("12345678", index)
                self.assertNotIn("private-password", index)
                self.assertIn("main@example.com", index)
                self.assertEqual(
                    accounts.cargar_cuenta(profile["id"]),
                    accounts.CuentaFuvex(
                        profile["id"],
                        "Cuenta principal",
                        "12345678",
                        "private-password",
                        "main@example.com",
                    ),
                )
                self.assertEqual(
                    json.loads(
                        keyring.get_password(
                            accounts.SERVICE_NAME, profile["id"]
                        )
                    )["contrasena"],
                    "private-password",
                )

    def test_updating_account_keeps_id_and_delete_removes_index_and_secret(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            index_path = Path(temporary_directory) / "accounts.json"
            keyring = MemoryKeyring()
            with (
                patch.object(accounts, "ACCOUNT_INDEX_PATH", index_path),
                patch.object(accounts, "_keyring_seguro", return_value=keyring),
            ):
                first = accounts.guardar_cuenta(
                    "Mamá", "87654321", "first-password"
                )
                updated = accounts.guardar_cuenta(
                    "Mamá", "87654321", "new-password", cuenta_id=first["id"]
                )

                self.assertEqual(first["id"], updated["id"])
                self.assertEqual(len(accounts.listar_cuentas()), 1)
                self.assertEqual(
                    accounts.cargar_cuenta(first["id"]).contrasena,
                    "new-password",
                )

                accounts.eliminar_cuenta(first["id"])

                self.assertEqual(accounts.listar_cuentas(), [])
                self.assertNotIn(
                    (accounts.SERVICE_NAME, first["id"]), keyring.values
                )


if __name__ == "__main__":
    unittest.main()
