# Autogestionador

Automatiza el filtrado y registro de prospectos en Fuvex a partir de los datos
de Supabase. Usa Brave para acceder a Fuvex y Google, y consulta HeyLocate para
identificar la operadora del teléfono. Si HeyLocate no devuelve una operadora
válida, el registro usa Bitel.

## Requisitos

- Windows.
- Python 3.10 o superior.
- Brave instalado.
- Acceso a Supabase y a las cuentas de Fuvex y Google que se usarán.

## Instalación

Abre PowerShell en la carpeta del repositorio y ejecuta:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edita `.env` y completa `SUPABASE_URL` y `SUPABASE_KEY`. Las credenciales de
Fuvex y el correo de Google son opcionales en ese archivo: se pueden ingresar
desde la ventana de cuentas descrita abajo.

## Ejecutar

```powershell
.\.venv\Scripts\python.exe -m src.main
```

Antes de abrir Brave, el programa muestra una ventana para administrar las
cuentas:

1. Pulsa **Agregar** y completa un nombre de perfil, el usuario/DNI y la
   contraseña de Fuvex. El correo de Google es opcional; ingresarlo permite que
   el programa elija esa cuenta cuando Google muestre el selector.
2. Selecciona el perfil y pulsa **Usar cuenta**.
3. Usa **Editar** para actualizar sus datos o **Eliminar** para quitar el perfil.

Si `FUVEX_USER`, `FUVEX_PASS` o `GOOGLE_ACCOUNT_EMAIL` están en `.env`, sus
valores se proponen inicialmente al agregar una cuenta.

## Cuentas, credenciales y sesiones

- Las contraseñas y el usuario/DNI se guardan en **Windows Credential Manager**.
- El nombre del perfil y el correo de Google se guardan localmente en
  `%LOCALAPPDATA%\Autogestionador\accounts.json`.
- El programa reutiliza el perfil habitual de Brave en
  `%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data`, donde pueden estar las
  sesiones existentes de Google y Fuvex. Las cuentas seleccionadas en este
  equipo usan ese mismo perfil de navegador.
- Brave se inicia con el sandbox de Chromium habilitado para mantener las
  protecciones del navegador durante la autenticación.
- Las cuentas, credenciales y sesiones son locales a cada computadora; no se
  comparten ni se suben al repositorio. Agrega cada cuenta una vez en cada equipo.
- Cierra todas las ventanas de Brave antes de iniciar el programa. Si Brave no
  encuentra el perfil habitual, detendrá el inicio en lugar de crear uno vacío.

## Historial mensual de clientes

El filtrado consulta `clientes.historial` en Supabase, un JSON organizado por año
y mes. Si el mes actual ya tiene un resultado (`0` o `1`), no vuelve a enviar ese
cliente a Fuvex durante el mismo mes. Un resultado rojo (`0`) lo excluye del
filtrado hasta que hayan pasado tres meses desde ese mes; un resultado verde
(`1`) evita repetir el filtro ese mes, pero no se interpreta como confirmación
de que se desembolsó un préstamo.

Entre los clientes elegibles, primero se envían los que tengan un resultado
verde (`1`) previo en `historial`; entre ellos se prioriza el verde más reciente
y luego el monto.

Después de cada filtro confirmado, lee la tarjeta de Fuvex asociada al DNI y
actualiza en Supabase `monto` (préstamo máximo), `cuota`, `deuda`, `estado`
(`aplica`/`no aplica`) y el resultado del mes en `historial`. Si la tarjeta roja
no muestra monto o cuota, conserva los valores que ya estaban guardados. Si no
encuentra la tarjeta, lo informa y marca el DNI como `filtrado` para evitar
reenviarlo inmediatamente.

Los clientes sin un número de teléfono peruano válido se omiten y nunca se
envían a Fuvex para filtrar o registrar.

No agregues contraseñas ni claves reales a Git. `.env` está excluido por
`.gitignore`; comparte solo `.env.example`, que contiene valores de ejemplo.

## Configuración opcional

| Variable | Uso |
| --- | --- |
| `BRAVE_PATH` | Ruta a `brave.exe` si Brave no se encuentra automáticamente. |
| `BRAVE_USER_DATA` | Ruta al perfil habitual de Brave. Si se omite, se usa `%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data`. |
| `GOOGLE_LOGIN_REMINDER_SECONDS` | Frecuencia de los avisos si Google requiere una acción manual (por defecto, 600 segundos). |
| `FUVEX_INTERVAL_SECONDS` | Intervalo de revisión del filtrado (por defecto, 60 segundos). |
| `FUVEX_REGISTRATION_CHECK_SECONDS` | Intervalo de revisión de registros aprobados (por defecto, 60 segundos). |
| `FUVEX_FILTER_DELAY_MIN_SECONDS` / `FUVEX_FILTER_DELAY_MAX_SECONDS` | Rango de pausa entre filtros (por defecto, 10–15 segundos). |
| `FUVEX_REGISTRATION_DELAY_SECONDS` | Pausa mínima entre registros (por defecto, 60 segundos). |
| `FUVEX_RESULT_WAIT_SECONDS` | Tiempo máximo de espera por el resultado de un filtro. |
| `FUVEX_MIN_AMOUNT` | Monto mínimo para considerar prospectos (por defecto, 5000). |

Consulta `.env.example` para la lista completa de variables.

## Pruebas

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
```

## Solución de problemas

- **No aparece la cuenta de Google:** comprueba que el correo del perfil esté
  escrito correctamente. Si Google no muestra esa cuenta, selecciónala
  manualmente en Brave o edita el perfil.
- **Fuvex solicita iniciar sesión:** completa el acceso o la verificación en
  Brave. No cierres la ventana mientras el programa está trabajando.
- **Google rechaza el navegador automatizado:** el programa abre el perfil de
  Brave en una ventana normal. Completa el acceso, espera al menú de Fuvex, cierra
  esa ventana y pulsa Enter en la terminal para reanudar la automatización.
- **No se pudo guardar la contraseña:** verifica que Windows Credential Manager
  esté disponible y vuelve a guardar el perfil.
- **No se encuentra el perfil de Brave:** comprueba que Brave esté instalado y
  que `BRAVE_USER_DATA` apunte al perfil habitual.
- **Brave no se encuentra:** instala Brave o establece `BRAVE_PATH` en `.env`.
- **El programa se cancela antes de iniciar:** vuelve a ejecutarlo y selecciona
  un perfil guardado o agrega uno nuevo.
