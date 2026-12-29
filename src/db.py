import json
import math
import os
import re
import unicodedata
from datetime import date

from dotenv import load_dotenv
from supabase import create_client

load_dotenv()

supabase_url = os.getenv("SUPABASE_URL")
supabase_key = os.getenv("SUPABASE_KEY")
if not supabase_url or not supabase_key:
    raise RuntimeError("Configura SUPABASE_URL y SUPABASE_KEY en el archivo .env.")

supabase = create_client(supabase_url, supabase_key)

try:
    MONTO_MINIMO = float(os.getenv("FUVEX_MIN_AMOUNT", "5000"))
except ValueError as exc:
    raise RuntimeError("FUVEX_MIN_AMOUNT debe ser un monto numerico.") from exc
if MONTO_MINIMO < 0:
    raise RuntimeError("FUVEX_MIN_AMOUNT no puede ser negativo.")


def _monto_numerico(valor):
    try:
        return float(str(valor or "0").replace(",", "").strip())
    except (TypeError, ValueError):
        return 0.0


def _celular_peruano(valor):
    """Devuelve el celular peruano en nueve digitos o None si no es valido."""
    texto = str(valor or "").strip()
    if texto.endswith(".0"):
        texto = texto[:-2]
    digitos = re.sub(r"\D", "", texto)
    if len(digitos) == 11 and digitos.startswith("51"):
        digitos = digitos[2:]
    if len(digitos) == 9 and digitos.startswith("9"):
        return digitos
    return None


def _normalizar_mes(valor):
    texto = unicodedata.normalize("NFKD", str(valor))
    texto = "".join(caracter for caracter in texto if not unicodedata.combining(caracter))
    return texto.strip().lower()


_MESES_HISTORIAL = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}
_NOMBRES_MESES = (
    "Enero",
    "Febrero",
    "Marzo",
    "Abril",
    "Mayo",
    "Junio",
    "Julio",
    "Agosto",
    "Septiembre",
    "Octubre",
    "Noviembre",
    "Diciembre",
)


def _leer_historial_mensual(historial):
    if historial is None:
        return []
    if isinstance(historial, str):
        try:
            historial = json.loads(historial)
        except json.JSONDecodeError as exc:
            raise ValueError("El historial del cliente no contiene JSON válido.") from exc
    if not isinstance(historial, dict):
        raise ValueError("El historial del cliente debe ser un objeto JSON.")

    resultados = []
    for anio_texto, meses in historial.items():
        try:
            anio = int(anio_texto)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"El historial contiene un año inválido: {anio_texto!r}."
            ) from exc
        if not isinstance(meses, dict):
            raise ValueError(f"El historial del año {anio} debe ser un objeto JSON.")

        for nombre_mes, resultado in meses.items():
            if resultado is None:
                continue
            mes = _MESES_HISTORIAL.get(_normalizar_mes(nombre_mes))
            if mes is None:
                raise ValueError(
                    f"El historial contiene un mes inválido: {nombre_mes!r}."
                )
            if resultado not in (0, "0", False, 1, "1", True):
                raise ValueError(
                    f"El resultado de historial para {nombre_mes} debe ser 0, 1 o null."
                )
            resultados.append((anio, mes, int(resultado)))
    return resultados


def _historial_permite_filtrar(historial, hoy=None):
    """Evita repetir el mes actual y respeta tres meses tras un resultado rojo."""
    fecha_actual = hoy or date.today()
    meses_desde_resultado_rojo = 3
    for anio, mes, resultado in _leer_historial_mensual(historial):
        if resultado == 0:
            diferencia_meses = (
                (fecha_actual.year - anio) * 12 + fecha_actual.month - mes
            )
            if diferencia_meses < meses_desde_resultado_rojo:
                return False
        elif anio == fecha_actual.year and mes == fecha_actual.month:
            return False

    return True


def _prioridad_historial_verde(historial):
    """Devuelve el mes del verde más reciente para ordenar clientes primero."""
    return max(
        (
            anio * 12 + mes
            for anio, mes, resultado in _leer_historial_mensual(historial)
            if resultado == 1
        ),
        default=0,
    )


def obtener_pendientes(excluir_dnis=None, cantidad=2):
    """Lee hasta los mejores pendientes válidos de cada estado, mayor monto primero."""
    if cantidad <= 0:
        return []
    excluir_dnis = excluir_dnis or set()
    filas_por_dni = {}
    estados_sin_procesar = (None, "None", "pendiente", "no aplica")

    for estado in estados_sin_procesar:
        inicio = 0
        validos_estado = 0
        while True:
            consulta = (
                supabase.table("clientes")
                .select("dni,nombre,celular,monto,estado,historial")
                .gte("monto", MONTO_MINIMO)
                .lte("monto", 99999)
                .order("monto", desc=True)
                .order("dni")
            )
            if estado is None:
                consulta = consulta.is_("estado", "null")
            else:
                consulta = consulta.eq("estado", estado)

            respuesta = consulta.range(inicio, inicio + 99).execute()
            datos = respuesta.data
            pagina = datos if isinstance(datos, list) else []
            for fila in pagina:
                if not isinstance(fila, dict):
                    continue
                if not _historial_permite_filtrar(
                    fila.get("historial")
                ):
                    continue
                dni = str(fila.get("dni", "")).strip()
                celular = _celular_peruano(fila.get("celular"))
                nombre = str(fila.get("nombre", "")).strip()
                if (
                    re.fullmatch(r"\d{8}", dni)
                    and celular is not None
                    and nombre.lower() not in {"", "none", "null"}
                    and dni not in excluir_dnis
                ):
                    if dni not in filas_por_dni:
                        fila = dict(fila)
                        fila["celular"] = celular
                        filas_por_dni[dni] = fila
                        validos_estado += 1
            if validos_estado >= cantidad:
                break
            if len(pagina) < 100:
                break
            inicio += 100

    filas = sorted(
        filas_por_dni.values(),
        key=lambda fila: (
            _prioridad_historial_verde(fila.get("historial")),
            _monto_numerico(fila.get("monto")),
        ),
        reverse=True,
    )
    return filas[:cantidad]


def obtener_aplicas_no_registrados(excluir_dnis=None, cantidad=50):
    """Obtiene clientes cuyo filtro ya dio aplica pero que aun no se registraron.

    Sirve de fallback cuando la lista de Fuvex no se puede leer por scraping,
    para que los prospectos aprobados no se queden acumulados sin registrar.
    """
    if cantidad <= 0:
        return []
    excluir_dnis = excluir_dnis or set()
    filas_por_dni = {}
    estados_aplica = ("aplica",)

    for estado in estados_aplica:
        inicio = 0
        while True:
            consulta = (
                supabase.table("clientes")
                .select("dni,nombre,celular,monto,estado,historial")
                .eq("estado", estado)
                .gte("monto", MONTO_MINIMO)
                .lte("monto", 99999)
                .order("monto", desc=True)
                .order("dni")
            )
            respuesta = consulta.range(inicio, inicio + 99).execute()
            datos = respuesta.data
            pagina = datos if isinstance(datos, list) else []
            for fila in pagina:
                if not isinstance(fila, dict):
                    continue
                dni = str(fila.get("dni", "")).strip()
                celular = _celular_peruano(fila.get("celular"))
                nombre = str(fila.get("nombre", "")).strip()
                if (
                    re.fullmatch(r"\d{8}", dni)
                    and celular is not None
                    and nombre.lower() not in {"", "none", "null"}
                    and dni not in excluir_dnis
                ):
                    if dni not in filas_por_dni:
                        fila = dict(fila)
                        fila["celular"] = celular
                        filas_por_dni[dni] = fila
            if len(pagina) < 100:
                break
            inicio += 100

    filas = sorted(
        filas_por_dni.values(),
        key=lambda fila: (
            _prioridad_historial_verde(fila.get("historial")),
            _monto_numerico(fila.get("monto")),
        ),
        reverse=True,
    )
    return filas[:cantidad]


def obtener_pendiente_por_dni(dni):
    """Busca la fila aun no procesada asociada a un filtro verde existente."""
    for estado in (None, "None", "pendiente", "filtrado", "aplica"):
        consulta = (
            supabase.table("clientes")
            .select("dni,nombre,celular,monto,estado")
            .eq("dni", str(dni).strip())
            .gte("monto", MONTO_MINIMO)
            .lte("monto", 99999)
        )
        if estado is None:
            consulta = consulta.is_("estado", "null")
        else:
            consulta = consulta.eq("estado", estado)
        respuesta = consulta.limit(1).execute()
        datos = respuesta.data
        if isinstance(datos, list) and datos:
            fila = datos[0]
            if not isinstance(fila, dict):
                continue
            nombre = str(fila.get("nombre", "")).strip().lower()
            celular = _celular_peruano(fila.get("celular"))
            if nombre not in {"", "none", "null"} and celular is not None:
                fila = dict(fila)
                fila["celular"] = celular
                return fila
    return None


def actualizar_estado_dni(dni, estado):
    respuesta = (
        supabase.table("clientes")
        .update({"estado": estado})
        .eq("dni", str(dni).strip())
        .select("dni")
        .execute()
    )
    if not respuesta.data:
        raise RuntimeError("No se actualizo la fila; confirma que el DNI exista en Supabase.")


def actualizar_resultado_filtro(dni, resultado):
    """Guarda en Supabase el resultado mensual y los datos visibles de Fuvex."""
    resultado_historial = resultado.get("resultado_historial")
    estado = resultado.get("estado")
    fecha = resultado.get("fecha")
    if resultado_historial not in (0, 1) or estado not in {"aplica", "no aplica"}:
        raise ValueError("El resultado de Fuvex no contiene una validación reconocida.")
    if not isinstance(fecha, date):
        raise ValueError("El resultado de Fuvex no contiene una fecha válida.")

    consulta = (
        supabase.table("clientes")
        .select("historial")
        .eq("dni", str(dni).strip())
        .limit(1)
        .execute()
    )
    filas = consulta.data
    if not isinstance(filas, list) or not filas:
        raise RuntimeError(f"No se encontró el DNI {dni} en Supabase.")
    historial = filas[0].get("historial")
    if isinstance(historial, str):
        try:
            historial = json.loads(historial)
        except json.JSONDecodeError as exc:
            raise ValueError("El historial del cliente no contiene JSON válido.") from exc
    if historial is None:
        historial = {}
    if not isinstance(historial, dict):
        raise ValueError("El historial del cliente debe ser un objeto JSON.")

    meses = historial.setdefault(str(fecha.year), {})
    if not isinstance(meses, dict):
        raise ValueError(f"El historial del año {fecha.year} debe ser un objeto JSON.")
    nombre_mes = next(
        (
            existente
            for existente in meses
            if _MESES_HISTORIAL.get(_normalizar_mes(existente)) == fecha.month
        ),
        _NOMBRES_MESES[fecha.month - 1],
    )
    meses[nombre_mes] = resultado_historial

    actualizacion = {"estado": estado, "historial": historial}
    for campo in ("monto", "cuota", "deuda"):
        valor = resultado.get(campo)
        if valor is not None:
            numero = float(valor)
            if not math.isfinite(numero):
                raise ValueError(f"El valor de {campo} no es un número finito.")
            actualizacion[campo] = numero

    respuesta = (
        supabase.table("clientes")
        .update(actualizacion)
        .eq("dni", str(dni).strip())
        .select("dni")
        .execute()
    )
    if not respuesta.data:
        raise RuntimeError(f"No se pudo guardar el resultado del DNI {dni} en Supabase.")
