# COMPRESION DE CONTEXTO - RESUMEN DE TRABAJO REALIZADO (2026-11-27)

## ENTORNO
- Rubi vive en el disco D: /d/rubi_as/ (vista MSYS: /d/rubi_as/)
- No se deben dejar archivos en C:\d\rubi_as/ (vista de file_write, fuera del disco)
- Estado del proyecto: integrar herramienta numérica metodos() mediante metodos.py

## ARCHIVOS EN EL DISCO D (completos)
- /d/rubi_as/rubi.py (413 lineas) - motor
- /d/rubi_as/herramientas.py - herramientas generales, incluye metodos()
- /d/rubi_as/metodos.py - metodos numericos (REGISTRO_METODOS, ejecutar_metodo_flex)
- /d/rubi_as/herramientas_usuario/ - herramientas del usuario
- /d/rubi_as/estado/ - archivos de estado
- /d/rubi_as/logs/ - historial

## INTEGRACION
- herramientas.py: agregar herramienta metodos() que clasifique y ejecute metodos
- metodos.py: REGISTRO_METODOS con firma, cuanto aplica, condiciones, fallos
- rubi.py: usar H.metodos() vía ejecutar_herramientas() y H.REGISTRO

## PROBLEMA CONOCIDO
- Metodos.py tiene claves inconsistentes en REGISTRO_METODOS: algunas usan
  "cuando_aplica" (sin tilde), otras "cuando_aplica" (con tilde).
- La funcion metodos() en herramientas.py accede con "cuand_aplica" (con tilde)
  por lo que falla con las claves sin tilde. Corregir a usar la misma clave
  en todas partes.

## RESTO
- El usuario esta trabajando en otros temas; este resumen es para q el contexto
  no se agote. No se necesita mas accion ahora mismo.
