import json
import os
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

import keyring
from keyring.backends.Windows import WinVaultKeyring
from keyring.errors import KeyringError, PasswordDeleteError


SERVICE_NAME = "Autogestionador.Fuvex"
LOCAL_APP_DATA = Path(
    os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")
)
ACCOUNT_INDEX_PATH = LOCAL_APP_DATA / "Autogestionador" / "accounts.json"


def _id_de_cuenta_valido(valor):
    if not isinstance(valor, str):
        return False
    try:
        uuid.UUID(valor)
    except ValueError:
        return False
    return True


@dataclass(frozen=True)
class CuentaFuvex:
    id: str
    nombre: str
    usuario: str
    contrasena: str = field(repr=False)
    correo_google: str = ""


def _keyring_seguro():
    if os.name != "nt":
        raise RuntimeError(
            "El almacenamiento seguro de cuentas está disponible en Windows."
        )
    backend = keyring.get_keyring()
    if not isinstance(backend, WinVaultKeyring):
        keyring.set_keyring(WinVaultKeyring())
    return keyring


def _leer_indice():
    try:
        contenido = ACCOUNT_INDEX_PATH.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    except OSError as exc:
        raise RuntimeError(
            f"No se pudo leer el índice local de cuentas: {exc}"
        ) from exc

    try:
        datos = json.loads(contenido)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            "El índice local de cuentas está dañado; no se modificó."
        ) from exc
    if not isinstance(datos, list) or any(
        not isinstance(perfil, dict)
        or not _id_de_cuenta_valido(perfil.get("id"))
        or not isinstance(perfil.get("nombre"), str)
        or not isinstance(perfil.get("correo_google", ""), str)
        for perfil in datos
    ):
        raise RuntimeError("El índice local de cuentas tiene un formato inválido.")
    return datos


def _guardar_indice(perfiles):
    ruta = ACCOUNT_INDEX_PATH
    temporal = None
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=ruta.parent,
            prefix="accounts-",
            suffix=".tmp",
            delete=False,
        ) as archivo:
            temporal = Path(archivo.name)
            json.dump(perfiles, archivo, ensure_ascii=False, indent=2)
            archivo.write("\n")
        os.replace(temporal, ruta)
    except OSError as exc:
        raise RuntimeError(
            f"No se pudo guardar el índice local de cuentas: {exc}"
        ) from exc
    finally:
        if temporal is not None and temporal.exists():
            temporal.unlink()


def listar_cuentas():
    return _leer_indice()


def guardar_cuenta(nombre, usuario, contrasena, correo_google="", cuenta_id=None):
    nombre = str(nombre or "").strip()
    usuario = str(usuario or "").strip()
    contrasena = str(contrasena or "")
    correo_google = str(correo_google or "").strip()
    if not nombre or not usuario or not contrasena:
        raise ValueError("Nombre, usuario/DNI y contraseña son obligatorios.")

    perfiles = _leer_indice()
    cuenta_id = str(uuid.UUID(cuenta_id)) if cuenta_id else str(uuid.uuid4())
    perfil = {
        "id": cuenta_id,
        "nombre": nombre,
        "correo_google": correo_google,
    }
    actualizados = [
        existente for existente in perfiles if existente["id"] != cuenta_id
    ]
    actualizados.append(perfil)

    contenido = json.dumps(
        {
            "usuario": usuario,
            "contrasena": contrasena,
            "correo_google": correo_google,
        },
        ensure_ascii=False,
    )
    almacen = _keyring_seguro()
    try:
        almacen.set_password(SERVICE_NAME, cuenta_id, contenido)
    except KeyringError as exc:
        raise RuntimeError(
            f"Windows no pudo guardar la contraseña de forma segura: {exc}"
        ) from exc
    _guardar_indice(actualizados)
    return perfil


def cargar_cuenta(cuenta_id):
    perfil = next(
        (perfil for perfil in _leer_indice() if perfil["id"] == cuenta_id),
        None,
    )
    if perfil is None:
        raise ValueError("La cuenta seleccionada ya no existe.")
    almacen = _keyring_seguro()
    try:
        contenido = almacen.get_password(SERVICE_NAME, cuenta_id)
    except KeyringError as exc:
        raise RuntimeError(
            f"Windows no pudo leer la contraseña guardada: {exc}"
        ) from exc
    if not contenido:
        raise RuntimeError(
            f"No se encontró la contraseña segura de «{perfil['nombre']}». "
            "Edita la cuenta y vuelve a guardarla."
        )
    try:
        credenciales = json.loads(contenido)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"Las credenciales seguras de «{perfil['nombre']}» están dañadas."
        ) from exc
    if not all(
        isinstance(credenciales.get(campo), str)
        for campo in ("usuario", "contrasena", "correo_google")
    ):
        raise RuntimeError(
            f"Las credenciales seguras de «{perfil['nombre']}» tienen un formato inválido."
        )
    return CuentaFuvex(
        id=cuenta_id,
        nombre=perfil["nombre"],
        usuario=credenciales["usuario"],
        contrasena=credenciales["contrasena"],
        correo_google=credenciales["correo_google"],
    )


def eliminar_cuenta(cuenta_id):
    perfiles = _leer_indice()
    perfil = next(
        (perfil for perfil in perfiles if perfil["id"] == cuenta_id),
        None,
    )
    if perfil is None:
        raise ValueError("La cuenta seleccionada ya no existe.")
    almacen = _keyring_seguro()
    try:
        almacen.delete_password(SERVICE_NAME, cuenta_id)
    except PasswordDeleteError:
        pass
    except KeyringError as exc:
        raise RuntimeError(
            f"Windows no pudo eliminar la contraseña guardada: {exc}"
        ) from exc
    _guardar_indice(
        [existente for existente in perfiles if existente["id"] != cuenta_id]
    )


class _VentanaCuentas:
    def __init__(self):
        self.raiz = tk.Tk()
        self.raiz.title("Autogestionador - elegir cuenta")
        self.raiz.geometry("650x390")
        self.raiz.minsize(560, 330)
        self.cuenta = None
        self.raiz.protocol("WM_DELETE_WINDOW", self.raiz.destroy)

        contenedor = ttk.Frame(self.raiz, padding=16)
        contenedor.pack(fill="both", expand=True)
        ttk.Label(
            contenedor,
            text="Selecciona la cuenta de Fuvex para esta ejecución",
            font=("", 12, "bold"),
        ).pack(anchor="w", pady=(0, 10))
        ttk.Label(
            contenedor,
            text=(
                "Las cuentas se guardan solo en este equipo. "
                "Puedes agregar una distinta para cada persona."
            ),
        ).pack(anchor="w", pady=(0, 10))

        self.tabla = ttk.Treeview(
            contenedor,
            columns=("google",),
            show="tree headings",
            selectmode="browse",
            height=8,
        )
        self.tabla.heading("#0", text="Perfil")
        self.tabla.heading("google", text="Cuenta de Google")
        self.tabla.column("#0", width=220, anchor="w")
        self.tabla.column("google", width=350, anchor="w")
        self.tabla.pack(fill="both", expand=True)
        self.tabla.bind("<Double-1>", self._doble_clic)

        botones = ttk.Frame(contenedor)
        botones.pack(fill="x", pady=(12, 0))
        ttk.Button(botones, text="Agregar", command=self._agregar).pack(
            side="left"
        )
        ttk.Button(botones, text="Editar", command=self._editar).pack(
            side="left", padx=(8, 0)
        )
        ttk.Button(botones, text="Eliminar", command=self._eliminar).pack(
            side="left", padx=(8, 0)
        )
        ttk.Button(botones, text="Usar cuenta", command=self._usar).pack(
            side="right"
        )
        self._actualizar()

    def _actualizar(self, seleccionar_id=None):
        for item in self.tabla.get_children():
            self.tabla.delete(item)
        for perfil in listar_cuentas():
            cuenta_google = perfil.get("correo_google", "")
            self.tabla.insert(
                "",
                "end",
                iid=perfil["id"],
                text=perfil["nombre"],
                values=(cuenta_google or "Elegir al iniciar sesión",),
            )
        if seleccionar_id and self.tabla.exists(seleccionar_id):
            self.tabla.selection_set(seleccionar_id)
            self.tabla.focus(seleccionar_id)

    def _doble_clic(self, evento):
        identificador = self.tabla.identify_row(evento.y)
        if identificador:
            self.tabla.selection_set(identificador)
            self._usar()

    def _id_seleccionado(self):
        seleccion = self.tabla.selection()
        if not seleccion:
            messagebox.showinfo(
                "Selecciona una cuenta",
                "Primero selecciona un perfil de la lista.",
                parent=self.raiz,
            )
            return None
        return seleccion[0]

    def _formulario(self, perfil=None):
        existente_id = perfil["id"] if perfil else None
        valores = {
            "nombre": perfil["nombre"] if perfil else "",
            "usuario": perfil["usuario"] if perfil else os.getenv("FUVEX_USER", ""),
            "contrasena": (
                perfil["contrasena"] if perfil else os.getenv("FUVEX_PASS", "")
            ),
            "correo_google": (
                perfil["correo_google"]
                if perfil
                else os.getenv("GOOGLE_ACCOUNT_EMAIL", "")
            ),
        }
        ventana = tk.Toplevel(self.raiz)
        ventana.title("Editar cuenta" if perfil else "Agregar cuenta")
        ventana.transient(self.raiz)
        ventana.resizable(False, False)
        marco = ttk.Frame(ventana, padding=16)
        marco.pack(fill="both", expand=True)
        campos = (
            ("Nombre del perfil", "nombre", False),
            ("Usuario Fuvex / DNI", "usuario", False),
            ("Contraseña Fuvex", "contrasena", True),
            ("Correo de Google (opcional)", "correo_google", False),
        )
        entradas = {}
        for fila, (etiqueta, clave, secreto) in enumerate(campos):
            ttk.Label(marco, text=etiqueta).grid(
                row=fila, column=0, sticky="w", pady=5, padx=(0, 12)
            )
            if secreto:
                grupo_entrada = ttk.Frame(marco)
                entrada = ttk.Entry(grupo_entrada, width=32, show="*")
                entrada.pack(side="left", fill="x", expand=True)
                visible = tk.BooleanVar(master=ventana, value=False)

                def alternar_visibilidad(campo=entrada, estado=visible):
                    campo.configure(show="" if estado.get() else "*")

                ttk.Checkbutton(
                    grupo_entrada,
                    text="Mostrar contraseña",
                    variable=visible,
                    command=alternar_visibilidad,
                ).pack(side="left", padx=(8, 0))
                grupo_entrada.grid(row=fila, column=1, sticky="ew", pady=5)
            else:
                entrada = ttk.Entry(marco, width=42)
                entrada.grid(row=fila, column=1, sticky="ew", pady=5)
            entrada.insert(0, valores[clave])
            entradas[clave] = entrada

        def guardar():
            valores_nuevos = {
                clave: entrada.get()
                for clave, entrada in entradas.items()
            }
            try:
                perfil_guardado = guardar_cuenta(
                    valores_nuevos["nombre"],
                    valores_nuevos["usuario"],
                    valores_nuevos["contrasena"],
                    valores_nuevos["correo_google"],
                    existente_id,
                )
            except (OSError, RuntimeError, ValueError) as exc:
                messagebox.showerror("No se pudo guardar", str(exc), parent=ventana)
                return
            ventana.destroy()
            self._actualizar(perfil_guardado["id"])

        acciones = ttk.Frame(marco)
        acciones.grid(row=len(campos), column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(
            acciones, text="Cancelar", command=ventana.destroy
        ).pack(side="right")
        ttk.Button(acciones, text="Guardar", command=guardar).pack(
            side="right", padx=(0, 8)
        )
        def guardar_con_enter(evento):
            if evento.keysym == "Return":
                guardar()
                return "break"
            return None

        def cerrar_con_escape(evento):
            if evento.keysym == "Escape":
                ventana.destroy()
                return "break"
            return None

        ventana.bind("<Return>", guardar_con_enter)
        ventana.bind("<Escape>", cerrar_con_escape)
        ventana.grab_set()
        entradas["nombre"].focus_set()
        self.raiz.wait_window(ventana)

    def _agregar(self):
        self._formulario()

    def _editar(self):
        cuenta_id = self._id_seleccionado()
        if cuenta_id is None:
            return
        try:
            perfil = cargar_cuenta(cuenta_id)
        except (OSError, RuntimeError, ValueError) as exc:
            messagebox.showerror("No se pudo cargar", str(exc), parent=self.raiz)
            return
        self._formulario(
            {
                "id": perfil.id,
                "nombre": perfil.nombre,
                "usuario": perfil.usuario,
                "contrasena": perfil.contrasena,
                "correo_google": perfil.correo_google,
            }
        )

    def _eliminar(self):
        cuenta_id = self._id_seleccionado()
        if cuenta_id is None:
            return
        nombre = self.tabla.item(cuenta_id, "text")
        if not messagebox.askyesno(
            "Eliminar cuenta",
            f"¿Eliminar el perfil «{nombre}» y su contraseña guardada?",
            parent=self.raiz,
        ):
            return
        try:
            eliminar_cuenta(cuenta_id)
        except (OSError, RuntimeError, ValueError) as exc:
            messagebox.showerror("No se pudo eliminar", str(exc), parent=self.raiz)
            return
        self._actualizar()

    def _usar(self):
        cuenta_id = self._id_seleccionado()
        if cuenta_id is None:
            return
        try:
            self.cuenta = cargar_cuenta(cuenta_id)
        except (OSError, RuntimeError, ValueError) as exc:
            messagebox.showerror("No se pudo usar la cuenta", str(exc), parent=self.raiz)
            return
        self.raiz.destroy()


def seleccionar_cuenta():
    _keyring_seguro()
    try:
        ventana = _VentanaCuentas()
        ventana.raiz.mainloop()
    except tk.TclError as exc:
        raise RuntimeError(
            f"No se pudo abrir la ventana para elegir la cuenta: {exc}"
        ) from exc
    return ventana.cuenta
