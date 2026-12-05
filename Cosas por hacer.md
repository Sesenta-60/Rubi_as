# Cosas por hacer

Documento de continuidad del proyecto Rubi. Prioridades ordenadas para avanzar
sin perder las decisiones y el estado actual.

## Completado

- [x] Guardar por defecto memoria, calendario y configuracion en `estado/`,
  junto al proyecto, respetando `RUBI_DATA_DIR` como override.
- [x] Copiar el estado existente desde `%LOCALAPPDATA%\Rubi` a `estado/` sin
  borrar el original.
- [x] Hacer que los lanzadores usen Python del proyecto o del `PATH`, no una
  ruta de entorno personal fija.
- [x] Hacer que la busqueda de ejecutables use las unidades disponibles y
  agrupar las copias antiguas bajo `backup/legacy/`.
- [x] Permitir buscar recuerdos en español sin exigir que se escriban las
  tildes (por ejemplo, `cafe` encuentra `café`).

## Siguiente

1. **Probar la app compañera en un teléfono real.** Verificar chat, trazas de
   herramientas, tema oscuro, conservación del token, cierre de sesión,
   notificaciones locales y la geocerca instalada en una versión de desarrollo.
   Expo Go no admite la geocerca en segundo plano.
2. **Probar el traslado a otra computadora.** Copiar el proyecto completo,
   confirmar que Ollama, Python y las dependencias estan instalados, comprobar
   que Rubi abre el mismo calendario y memoria, y volver a instalar el inicio
   automatico en ese equipo.
3. **Endurecer el acceso al servidor privado.** Mantener VPN/TLS y evaluar
   autenticación por dispositivo y revocación individual; definir qué datos se
   guardan y por cuánto tiempo.
4. **Mejorar calendario y avisos.** Probar eventos y recordatorios en uso real,
   mantener edicion local offline y ajustar los avisos sin duplicados.
5. **Evaluar las rutinas con datos reales.** Confirmar que el aprendizaje de
   sueno se basa en suficientes noches de uso; ajustar los avisos de descanso y
   agua para que sean utiles, limitados y faciles de pausar.
6. **Mejorar observacion proactiva con controles claros.** Revisar salud del
   equipo y actividad de forma local; mostrar que observa Rubi, permitir pausar
   cada monitor y evitar almacenar contenido privado innecesario.
7. **Seguir fortaleciendo el agente.** Inferir por el contexto completo de la
   conversacion si necesita herramientas y cuales; evitar disparadores por
   palabras clave, planificar varios pasos, verificar resultados y crear
   herramientas reutilizables cuando las capacidades actuales no basten.

## Notas de continuidad

- Los datos portables estan en `estado/`; el respaldo anterior permanece en
  `%LOCALAPPDATA%\Rubi` y no se elimina automaticamente.
- `RUBI_DATA_DIR` tiene prioridad sobre la ruta portable predeterminada.
- La app móvil muestra las llamadas reales a herramientas, usa tema oscuro,
  conserva el token al editar la configuración y ofrece cierre de sesión en
  Ajustes. Los recordatorios locales se sincronizan al conectar o manualmente;
  falta comprobar su entrega en un teléfono real.
- Los mensajes móviles se guardan al ser aceptados por el servidor y llevan un
  identificador para consultar o reintentar sin ejecutar dos veces una petición
  incierta. El agente puede buscar procesos por nombre y solicitar un cierre
  normal con un PID confirmado; no fuerza el cierre.
- Cada respuesta de Rubi tiene un control desplegable con el resumen de actividad
  y las herramientas/resultados observados. No se expone razonamiento interno
  privado.
- Una herramienta sin salida utilizable se trata como fallo: el agente busca una
  alternativa dentro de sus límites, verifica primero el estado antes de repetir
  acciones que puedan duplicarse y no afirma éxito sin evidencia.
- Después de cada resultado de herramienta, el siguiente plan de acción se revisa
  de nuevo antes de ejecutarse. Ollama local completó una cadena de dos cálculos;
  en una simulación condicional propuso buscar y luego cerrar el PID ficticio,
  pero el cierre estuvo bloqueado y no se afectó ningún proceso real.
- La presencia puede ser manual o usar una geocerca opcional. Las coordenadas de
  casa se guardan solo en el teléfono y el servidor recibe únicamente casa/fuera.
  La geocerca en segundo plano requiere una versión de desarrollo; aún falta
  probarla físicamente. No hay avisos push remotos.
- Mantener las observaciones locales y explicitas: la inactividad de la PC no
  demuestra que el usuario salio de casa.
