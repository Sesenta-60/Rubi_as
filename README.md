# Rubi

Rubi es un agente local en Python que se comunica con un modelo ejecutado por Ollama.

## Inicio rapido

1. Instala Ollama y ejecuta Ollama en `127.0.0.1:11434`.
2. Instala las dependencias:

   ```bat
   py -m pip install -r requirements.txt
   ```

3. Ejecuta:

   ```bat
   Rubi.bat
   ```

Tambien puedes iniciar una tarea directamente:

```bat
py rubi.py "resuelve x^2-4=0 por biseccion"
```

## Estructura

- `rubi.py`: punto de entrada CLI y chat continuo.
- `rubi_core/`: cliente de Ollama, protocolo, ciclo multi-paso y auto-revisión del plan.
- `herramientas/`: herramientas modulares; `registro.py` centraliza aliases y despacho.
- `app_movil/`: app compañera para Android/iOS, hecha con Expo y TypeScript.
- `metodos/`: métodos individuales, catálogo, clasificación y ejecución.
- `herramientas_usuario/`: herramientas reutilizables creadas por Rubi o agregadas
  manualmente.
- `Modelfile.hermes`: persona y protocolo enviado a Ollama.
- `backup/legacy/`: versiones antiguas y copias históricas; no forman parte del
  flujo principal.
- `estado/` y `logs/`: datos generados durante la ejecucion.
- La memoria, el calendario y el estado de monitores se guardan por defecto en
  `estado/`, junto al proyecto, para que acompañen a Rubi al mover la carpeta.
  `RUBI_DATA_DIR` permite elegir otra ubicación; si se define, tiene prioridad.

El modulo raíz `registro.py` se conserva como reexportación de compatibilidad.
El agente procesa una sola acción por iteración y decide el siguiente paso con
el resultado observado; antes de responder o actuar, revisa una vez su borrador
y puede convertir una respuesta incompleta en un plan de herramientas. Después
de cada resultado vuelve al modelo para decidir el siguiente paso. Esta revisión
es interna; la conversación normal conserva una respuesta directa.
Los archivos antiguos se conservan en `backup/legacy/` (las instantáneas `.bak`
están en `backup/legacy/snapshots/`) y no se importan al ejecutar Rubi. Para
mover Rubi a otro equipo, copia la carpeta completa, incluida `estado/`, y vuelve
a instalar el inicio automático con `py rubi.py --instalar-inicio` en el equipo
nuevo. `estado/` está excluida de Git; al clonar el código, transfiere esa carpeta
por separado.
La personalidad del agente prioriza amabilidad, paciencia, organización,
protección de la privacidad y autonomía, educación, honestidad y proactividad
con criterio. Rubi debe diferenciar resultados comprobados de incertidumbre y
no afirmar que observó o completó algo sin evidencia.
Para diagnosticar una herramienta registrada, Rubi puede consultar su fuente con
`inspeccionar_herramienta` y proponer una reparación y pruebas. Esa inspección no
ejecuta ni modifica el código; una propuesta no está verificada y requiere
aprobación del usuario antes de ejecutar o aplicar la reparación. El ciclo no
implementa todavía la aplicación o reversión automática de reparaciones.
La antigua `memoria.txt` se importa una sola vez cuando se usa la memoria; se
conserva como copia de seguridad local y queda excluida por `.gitignore`.
La libreta admite búsqueda y gestión individual por ID. En el chat, `/memoria`
la muestra, `/borrar` explica cómo confirmar y `/borrar todo` elimina todas las
notas. Los datos de memoria se tratan como referencias, no como instrucciones.

`rubi_core/monitoreo.py` ofrece `GestorMonitores` para ejecutar callbacks de
monitoreo y guardar eventos localmente. Los monitores no arrancan por sí solos;
el servicio registra e inicia explícitamente los observadores habilitados.
El calendario offline se guarda como `calendario.json` dentro de esa carpeta de
datos, en formato legible/editable. Rubi puede listar, buscar, crear, editar y borrar
eventos por ID; las fechas se escriben en formato ISO local. El archivo usa esta
estructura:

```json
{
  "version": 1,
  "eventos": [
    {
      "id": "identificador-unico",
      "titulo": "Cita",
      "inicio": "2026-12-01T09:00:00-05:00",
      "fin": "2026-12-01T10:00:00-05:00",
      "descripcion": "",
      "recordatorio_minutos": 10
    }
  ]
}
```

En Windows, `py rubi.py --servicio` inicia un proceso residente que revisa el
calendario cada 30 segundos y observa el proceso en primer plano, la inactividad
y recursos del equipo cada 60 segundos. Registra nombres de procesos (no títulos
de ventanas), CPU, memoria y marcas de tiempo aproximadas de actividad; no captura
pantalla, pulsaciones ni contenido. Temperatura ACPI y
NVIDIA se incluyen solo si Windows o `nvidia-smi` exponen esos sensores. Ctrl+C
lo detiene.

El inicio automático no se instala sin autorización. Para activarlo al iniciar
sesión de Windows ejecuta `py rubi.py --instalar-inicio`; el lanzador abre una
consola visible con el servicio. `py rubi.py --quitar-inicio` retira únicamente
el lanzador de Rubi.

Al iniciar el servicio o ejecutar `/proactividad` se crea `proactividad.json`
junto al calendario. `/proactividad` muestra la configuración y el estado de los
monitores, `/avisos` consulta las alertas, `/actividad` muestra observaciones y
`/rutinas` resume el aprendizaje del horario y los recordatorios. La política y
los umbrales se vuelven a leer durante el servicio;
si cambias `intervalo_segundos`, reinícialo para aplicar el nuevo periodo:

```json
{
  "version": 1,
  "habilitada": true,
  "horas_silencio": {
    "habilitado": true,
    "desde": "22:00",
    "hasta": "08:00"
  },
  "pausa_tras_interaccion_minutos": 2,
  "max_notificaciones_dia": 5,
  "observacion_pc": {
    "habilitado": true,
    "intervalo_segundos": 60,
    "alerta_inactividad_minutos": 30,
    "umbral_cpu_pct": 90,
    "umbral_memoria_pct": 90,
    "umbral_temperatura_c": 85,
    "muestras_alerta": 3
  },
  "rutinas": {
    "agua": {
      "habilitada": true,
      "intervalo_minutos_min": 90,
      "intervalo_minutos_max": 150,
      "max_avisos_dia": 2
    },
    "sueno": {
      "habilitada": true,
      "noches_minimas": 4,
      "historial_dias": 14,
      "margen_minutos": 30
    }
  }
}
```

Por defecto, Rubi respeta el silencio nocturno, espera dos minutos tras una
interacción reciente con ella y envía como máximo cinco avisos al día. Un aviso
aplazado se entrega cuando vuelvan a cumplirse las reglas, siempre que el evento
no haya comenzado; no manda avisos atrasados. `habilitada: false` pausa los
avisos proactivos. La observación del equipo alerta si una aplicación sigue
abierta tras 30 minutos sin actividad o si CPU, memoria o un sensor térmico
superan el umbral durante tres muestras. Los eventos quedan en SQLite. Si el
equipo no expone temperatura, Rubi la marca como no disponible; no la estima.

La rutina de descanso aprende la hora aproximada en que dejas de usar la
computadora, usando hasta 14 días de marcas de tiempo guardadas localmente. Necesita cuatro
noches observadas y solo avisa si sigues usando el equipo cerca de tu horario
habitual; no afirma saber si estás dormido. La rutina de agua programa avisos en
intervalos aleatorios de 90 a 150 minutos y solo los entrega si detecta uso
reciente, con un máximo de dos al día. Ambas respetan las horas de silencio y el
límite general. El historial de aprendizaje contiene solo marcas de tiempo
aproximadas guardadas localmente, no pulsaciones, contenido
ni títulos de ventanas; `/rutinas` muestra el estado y permite comprobar cuándo
hay datos suficientes. Cada rutina se puede pausar en `proactividad.json`.

El contexto temporal se actualiza en cada decisión del modelo: hora local, duración
de la sesión, tiempo desde el último mensaje y pausa entre sesiones conocidas.
La app móvil permite indicar manualmente si estás en casa o fuera, o activar una
geocerca opcional en el teléfono. Esta usa la ubicación solo para detectar entradas
y salidas de la zona; guarda las coordenadas en el almacenamiento seguro del
teléfono y envía al servidor únicamente `casa` o `fuera`. La inactividad de la
computadora no demuestra que alguien haya salido de casa. Todavía no hay
seguimiento de contenido visto. Los callbacks deben atender la señal de
cancelación para detenerse limpiamente.

## App móvil

`app_movil/` contiene la app Android/iOS con Expo y TypeScript. Incluye chat con
historial en el servidor y muestra las herramientas y resultados que Rubi ejecutó
realmente en cada respuesta; que una llamada no haya devuelto error no garantiza
por sí solo que la tarea se completara. La configuración conserva el token si se
deja vacío al editarla y permite cerrar sesión desde Ajustes. La interfaz usa tema
oscuro.

La presencia puede indicarse manualmente o detectarse con una geocerca opcional.
La geocerca se configura mientras estás en casa, con radio de 100 a 1000 metros
(150 por defecto). Las coordenadas se guardan en el almacenamiento seguro del
teléfono; Rubi recibe solo `casa` o `fuera`. La detección del sistema operativo no
usa seguimiento GPS continuo. Para que funcione con la app cerrada hace falta una
versión de desarrollo instalada y conceder los permisos de ubicación en segundo
plano; Expo Go no admite esta función. Si no llega una actualización, la presencia
automática vence tras 24 horas. La presencia manual vence tras 15 minutos. Mientras
la app está abierta, la zona se comprueba cada cinco minutos.

También se pueden programar notificaciones locales para eventos del calendario:
al conceder permisos, sincroniza hasta 50 recordatorios de los próximos 30 días y
los actualiza al conectar. Si editas el calendario mientras la app está cerrada,
abre la app y pulsa «Actualizar avisos». «Probar notificación» programa un aviso
local para dentro de cinco segundos y espera hasta 15 segundos para confirmar que
el teléfono lo recibió; mantén Rubi abierta durante la prueba. Si no llega, revisa
los permisos de notificación del teléfono y que el canal no esté silenciado. Los
avisos ya programados pueden mostrarse
sin conexión y con la app cerrada; no hay sincronización en segundo plano ni
notificaciones push remotas. En Expo Go para Android, una advertencia de
`expo-notifications` puede referirse a push remotas (no usadas aquí): la
documentación del SDK 58 indica que las notificaciones locales siguen disponibles.
En Expo Go Rubi usa el canal predeterminado y no intenta crear el canal Android
personalizado; en una app instalada sí crea «Calendario de Rubi».
En Android 12 o posterior, los recordatorios pueden llegar con retraso si el
sistema no permite alarmas exactas. Rubi solicita ese permiso al sincronizar
recordatorios desde una app instalada; Expo Go no puede pedirlo para Rubi. Si los
permisos normales están desactivados, «Abrir ajustes de notificaciones del
teléfono» abre los ajustes de la app. Cambios nativos de permisos requieren
reconstruir e instalar la app de desarrollo.

`RubiTodo.bat` inicia Ollama si hace falta y abre el chat, el servicio local, la
API móvil y Expo en ventanas separadas. La API solo se inicia cuando encuentra
Tailscale activo y un par de certificados `.crt`/`.key` en
`%LOCALAPPDATA%\Rubi\certificados` (o en las variables de entorno de TLS). En el
primer inicio genera un token y lo guarda cifrado para la cuenta de Windows con
DPAPI; copia el token que muestra y pégalo en Configuración de la app. La URL se
forma con el nombre del certificado. Si el certificado o Tailscale no están
disponibles, el resto de Rubi se abre y la API móvil se omite.
Al volver a iniciar, el lanzador reemplaza una API anterior de este proyecto en
la misma dirección para cargar el código actualizado; deja abierta la nueva
ventana «Rubi API móvil».

Para iniciar la API, genera un secreto y configura el proceso en PowerShell:

```powershell
$env:RUBI_MOBILE_TOKEN = py -c "import secrets; print(secrets.token_urlsafe(32))"
Write-Output $env:RUBI_MOBILE_TOKEN
py rubi.py --movil
```

Genera el token una sola vez, guárdalo de forma privada y vuelve a asignar ese
mismo valor cada vez que inicies el servidor.

La API escucha solo en `127.0.0.1` por defecto. Para que el teléfono acceda, usa
una VPN privada, configura `RUBI_MOBILE_HOST` con la IPv4 privada del servidor y
configura `RUBI_MOBILE_TLS_CERT` y `RUBI_MOBILE_TLS_KEY` con un certificado válido
para esa dirección. La app solo acepta HTTPS; el teléfono debe confiar en la
cadena del certificado. No reenvíes el puerto a Internet. El token debe tener al
menos 32 caracteres y se guarda en el almacenamiento seguro del dispositivo.

Para abrir el proyecto móvil en Expo:

```powershell
Set-Location app_movil
npm install
npx expo start
```

En la pantalla de conexión introduce la URL HTTPS y el token del servidor.
El proceso de la API debe seguir ejecutándose para que la app funcione.

Para usar la geocerca en Android, instala Android Studio, conecta el teléfono con
la depuración USB activada y crea una versión de desarrollo desde `app_movil/`:

```powershell
npx expo run:android
```

Al activar la geocerca, permite ubicación mientras se usa la app y luego
«Permitir todo el tiempo» en los ajustes de Android. La opción de detección
automática solo aparece activa después de que el sistema inicie el monitoreo.
Puedes desactivarla desde la misma tarjeta de presencia o cerrar sesión desde
Ajustes; ambas acciones eliminan la zona guardada del teléfono. Para probar
cambios posteriores con Fast Refresh, inicia Expo en modo development client:

```powershell
npx expo start --dev-client
```

Para buscar archivos por nombre o tipo, usa
`buscar_archivos(consulta, ubicacion, tipo, alcance, limite)`. El alcance
`usuario` busca en una carpeta del perfil; `equipo` revisa unidades locales y
extraíbles accesibles, omitiendo directorios del sistema y con un límite de 45
segundos. Es una búsqueda de solo lectura. Para reproducir un audio, Rubi debe
buscar primero `tipo="audio"` y abrir la ruta confirmada con la aplicación
predeterminada. Si las herramientas existentes no resuelven la tarea, Rubi puede
crear una herramienta reutilizable, validar su sintaxis e interfaz, activarla y
usarla en esa misma tarea sin pedir `/confirmar`. El éxito solo se informa después
de invocarla y observar el resultado. Las herramientas generadas se cargan al
iniciar Rubi; los archivos agregados manualmente siguen activándose con
`/confirmar`.

## Pruebas

```bat
py -m unittest discover -s tests -v
```
