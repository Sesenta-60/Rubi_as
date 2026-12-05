import ast
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import herramientas.herramientas as herramientas_mod
import herramientas.registro as registro_mod
import herramientas as H
import rubi
from rubi_core import agent
from rubi_core import reflexion
from metodos import clasificar, ejecutar_metodo_flex


class RubiSmokeTests(unittest.TestCase):
    def setUp(self):
        def responder_chat(_mensajes):
            return {
                "kind": "chat",
                "reply": "Respuesta conversacional.",
            }

        clasificador = patch.object(
            agent,
            "clasificar_necesidad_herramientas",
            side_effect=responder_chat,
        )
        clasificador.start()
        self.addCleanup(clasificador.stop)

    def test_clasificador_semantico_usa_conversacion_y_herramientas_previas(self):
        mensajes = [
            {"role": "user", "content": "Abre Fracture Field"},
            {
                "role": "assistant",
                "content": "Fracture Field abierto.",
            },
            {
                "role": "user",
                "content": "revisa si sigue abierto y ciérralo si lo está",
            },
        ]
        plan = {
            "kind": "task",
            "steps": [{
                "tool": "procesos",
                "args": {
                    "accion": "buscar",
                    "consulta": "Fracture Field",
                },
            }],
        }
        with patch.object(
            reflexion,
            "llamar",
            return_value=json.dumps(plan),
        ) as llamar:
            decision = reflexion.clasificar_necesidad_herramientas(
                mensajes,
            )

        self.assertEqual(decision, plan)
        llamada = llamar.call_args.args[0]
        self.assertIn("Abre Fracture Field", [m["content"] for m in llamada])
        self.assertIn("no por una lista de palabras clave", llamada[-1]["content"])
        self.assertIn("es la tarea activa y tiene", llamada[-1]["content"])
        self.assertNotIn("Voy a comprobarlo", [m["content"] for m in llamada])

    def test_registro_metodos_se_puede_listar(self):
        salida = H.metodos(nombre=None)
        self.assertIn("biseccion", salida)
        self.assertIn("Cuándo aplica", salida)

    def test_biseccion_devuelve_resultado(self):
        resultado = ejecutar_metodo_flex(
            "biseccion",
            {"f": "x**2 - 4", "a": 0, "b": 3},
        )
        self.assertIn("solucion", resultado)
        self.assertAlmostEqual(float(resultado["solucion"]), 2.0, places=5)

    def test_clasificacion_numerica_se_exporta(self):
        clase, datos = clasificar("biseccion f(x)=x^2 - 4, intervalo [0,3]")
        self.assertEqual(clase, "raices")
        self.assertEqual(datos["f"], "x^2 - 4")

    def test_gauss_seidel_extrae_y_resuelve_sistema_desde_contexto(self):
        contexto = "4x + y + z = 9, x + 5y + z = 14, x + y + 6z = 21"
        clase, datos = clasificar(contexto)
        self.assertEqual(clase, "sistema_lineal")
        self.assertEqual(datos["variables"], ["x", "y", "z"])

        salida = H.metodos("gauss-seidel", contexto=contexto)
        solucion = ast.literal_eval(salida.split("== SOLUCIÓN ==\n", 1)[1])
        for valor, esperado in zip(solucion, (1, 2, 3)):
            self.assertAlmostEqual(valor, esperado, places=6)

    def test_solicitud_integral_simpson_pasa_por_el_modelo(self):
        mensaje = (
            "Calcula el valor aproximado de la integral de x² desde 0 hasta 1, "
            "utilizando la regla de Simpson con 4 subintervalos."
        )
        clase, datos = clasificar(mensaje)
        self.assertEqual(clase, "integral")
        self.assertEqual(datos, {"f": "x²", "a": 0.0, "b": 1.0, "n": 4})
        respuestas = iter([
            json.dumps({
                "kind": "next", "tool": "metodos",
                "args": {"nombre": "simpson", "datos": datos},
            }),
            json.dumps({"kind": "chat", "reply": "El resultado es aproximadamente 1/3."}),
        ])
        trazas = []
        with (
            patch.object(agent, "llamar", side_effect=lambda _mensajes: next(respuestas)),
            patch.object(agent, "reflexionar_sobre_plan",
                         side_effect=lambda _mensajes, plan: plan),
        ):
            salida, usadas = agent.procesar_mensaje(
                mensaje, base=H.BASE, on_tool_result=lambda *traza: trazas.append(traza)
            )
        self.assertIn("1/3", salida)
        self.assertEqual(len(usadas), 1)
        self.assertTrue(trazas[0][2])
        solucion = ast.literal_eval(trazas[0][1].split("== SOLUCIÓN ==\n", 1)[1])
        self.assertAlmostEqual(solucion, 1 / 3, places=12)

    def test_simpson_no_cambia_subintervalos_invalidos(self):
        for n in (3, 0, -2, 2.5, True):
            with self.subTest(n=n):
                resultado = H.ejecutar(
                    "metodos", {"nombre": "simpson",
                                "datos": {"f": "x²", "a": 0, "b": 1, "n": n}}
                )
                self.assertIn("requiere un número par y positivo", resultado)

    def test_despacho_rechaza_argumentos_desconocidos(self):
        resultado = H.ejecutar("calcular", {"expresion": "2+2", "method": "simpson"})
        self.assertTrue(resultado.startswith("Error:"))
        self.assertIn("method", resultado)
        self.assertEqual(H.ejecutar("calcular", {"expresion": "2+2"}), "Resultado: 4")
        resultado = H.ejecutar(
            "metodos", {"nombre": "simpson", "datos": {
                "f": "x²", "a": 0, "b": 1, "n": 4, "tolerancia": 0.1,
            }}
        )
        self.assertIn("Argumentos desconocidos", resultado)
        self.assertIn("tolerancia", resultado)

    def test_inspeccion_herramienta_no_ejecuta_funcion(self):
        with patch.object(registro_mod, "REGISTRO", {
            "calcular": (herramientas_mod.calcular, ["expresion"], ""),
        }):
            fuente = registro_mod.inspeccionar_herramienta("calcular")
        self.assertIn("def calcular(expresion):", fuente)
        self.assertTrue(registro_mod.inspeccionar_herramienta("inexistente").startswith("Error:"))
        fuente = H.ejecutar("inspeccionar_herramienta",
                            {"nombre": "metodos", "metodo": "simpson"})
        self.assertIn("def simpson(f, a, b, n=100):", fuente)

    def test_negacion_simpson_no_activada_por_palabras_clave(self):
        respuesta = {"kind": "chat", "reply": "Entendido, no usaré Simpson."}
        with (
            patch.object(agent, "llamar", return_value=json.dumps(respuesta)),
            patch.object(agent, "reflexionar_sobre_plan",
                         side_effect=lambda _mensajes, plan: plan),
            patch.object(agent, "_ejecutar_herramienta") as ejecutar,
        ):
            salida, usadas = agent.procesar_mensaje(
                "No calcules la integral con Simpson.", base=H.BASE
            )
        self.assertIn("no usaré Simpson", salida)
        self.assertEqual(usadas, [])
        ejecutar.assert_not_called()

    def test_fallo_permite_inspeccionar_y_proponer_sin_reparar(self):
        respuestas = iter([
            {"kind": "next", "tool": "calcular", "args": {"expresion": "x"}},
            {"kind": "next", "tool": "inspeccionar_herramienta",
             "args": {"nombre": "calcular"}},
            {"kind": "chat", "reply": "Propongo revisar la función antes de modificarla."},
        ])
        with (
            patch.object(agent, "llamar",
                         side_effect=lambda _mensajes: json.dumps(next(respuestas))),
            patch.object(agent, "reflexionar_sobre_plan",
                         side_effect=lambda _mensajes, plan: plan),
        ):
            salida, usadas = agent.procesar_mensaje(
                "Revisa por qué falla esta operación.", base=H.BASE
            )
        self.assertIn("Propongo", salida)
        self.assertEqual(len(usadas), 2)
        self.assertTrue(usadas[1].startswith("inspeccionar_herramienta("))

    def test_parser_argumentos(self):
        argumentos = rubi.parse_tool_args("nombre='archivo.txt', a=1")
        self.assertEqual(argumentos["nombre"], "archivo.txt")
        self.assertEqual(argumentos["a"], 1)

    def test_abrir_exe_confirma_el_pid_lanzado(self):
        with TemporaryDirectory() as temporal:
            ejecutable = Path(temporal) / "Editor.exe"
            ejecutable.touch()
            proceso = type("Proceso", (), {"pid": 4321})()
            with patch.object(
                herramientas_mod.subprocess,
                "Popen",
                return_value=proceso,
            ) as iniciar:
                resultado = H.abrir(str(ejecutable))

        self.assertIn("Proceso iniciado (PID 4321)", resultado)
        iniciar.assert_called_once()

    def test_busca_el_audio_mas_reciente_sin_incluir_otros_tipos(self):
        with TemporaryDirectory() as temporal:
            home = Path(temporal)
            descargas = home / "Downloads"
            descargas.mkdir()
            antiguo = descargas / "antiguo.mp3"
            reciente = descargas / "reciente.wav"
            no_audio = descargas / "documento.txt"
            for archivo in (antiguo, reciente, no_audio):
                archivo.write_text("test", encoding="utf-8")
            os.utime(antiguo, (100, 100))
            os.utime(reciente, (200, 200))
            os.utime(no_audio, (300, 300))
            with patch("herramientas.archivo.Path.home", return_value=home):
                resultado = H.buscar_archivo_reciente("Descargas", "audio")
                comodin = H.buscar_archivos(
                    consulta="*",
                    ubicacion="Descargas",
                    tipo="audio",
                    limite=1,
                )
        self.assertIn(str(reciente), resultado)
        self.assertNotIn(str(no_audio), resultado)
        self.assertIn(str(reciente), comodin)
        self.assertNotIn(str(no_audio), comodin)

    def test_buscar_archivo_reciente_no_sale_de_la_carpeta_del_usuario(self):
        with TemporaryDirectory() as temporal:
            home = Path(temporal) / "home"
            afuera = Path(temporal) / "afuera"
            home.mkdir()
            afuera.mkdir()
            with patch("herramientas.archivo.Path.home", return_value=home):
                resultado = H.buscar_archivo_reciente(str(afuera), "audio")
        self.assertIn("Error:", resultado)

    def test_busqueda_reciente_compatibilidad_usa_la_herramienta_catalogada(self):
        llamadas = []

        def buscar(**argumentos):
            llamadas.append(argumentos)
            return "resultado"

        registro = {
            "buscar_archivos": (
                buscar,
                ["consulta", "ubicacion", "tipo", "alcance", "limite"],
                "buscar",
            )
        }
        with patch.dict(H.REGISTRO, registro):
            resultado = H.ejecutar(
                "buscar_archivo_reciente",
                {"ubicacion": "Descargas", "tipo": "audio", "alcance": "equipo"},
            )
            catalogo = agent._catalogo_herramientas()

        self.assertEqual(resultado, "resultado")
        self.assertEqual(
            llamadas,
            [{
                "consulta": "",
                "limite": 1,
                "ubicacion": "Descargas",
                "tipo": "audio",
                "alcance": "equipo",
            }],
        )
        self.assertNotIn("buscar_archivo_reciente", catalogo)

    def test_busqueda_equipo_encuentra_archivos_en_otra_unidad(self):
        with TemporaryDirectory() as temporal:
            unidad = Path(temporal) / "unidad"
            carpeta = unidad / "Descargas"
            carpeta.mkdir(parents=True)
            archivo = carpeta / "tema.mp3"
            archivo.write_text("test", encoding="utf-8")
            with patch("herramientas.archivo._unidades_locales", return_value=[unidad]):
                resultado = H.buscar_archivos(
                    consulta="tema",
                    ubicacion="Descargas",
                    tipo="audio",
                    alcance="equipo",
                )
        self.assertIn(str(archivo), resultado)
        self.assertIn("todo el equipo", resultado)

    def test_herramienta_creada_se_activa_y_se_usa_sin_confirmacion(self):
        with TemporaryDirectory() as temporal:
            with (
                patch.object(herramientas_mod, "USER_TOOLS", Path(temporal)),
                patch.object(registro_mod, "USER_TOOLS", Path(temporal)),
                patch.dict(H.REGISTRO),
            ):
                (Path(temporal) / "tool_manual.py").write_text(
                    "def manual():\n    return 'manual'\n",
                    encoding="utf-8",
                )
                resultado_creacion = H.ejecutar(
                    "crear_herramienta",
                    {
                        "nombre": "normalizar_texto",
                        "descripcion": (
                            "Normaliza espacios de cualquier texto.\n"
                            "raise RuntimeError('description must remain a comment')"
                        ),
                        "codigo": (
                            'def normalizar_texto(texto):\n'
                            '    return " ".join(str(texto).split())'
                        ),
                    },
                )
                self.assertIn(
                    "Herramienta creada y activada: normalizar_texto(texto)",
                    resultado_creacion,
                )
                codigo_guardado = (
                    Path(temporal) / "tool_normalizar_texto.py"
                ).read_text(encoding="utf-8")
                self.assertNotIn(
                    "\nraise RuntimeError('description must remain a comment')",
                    codigo_guardado,
                )
                resultado = H.ejecutar(
                    "normalizar_texto", {"texto": "uno   dos"}
                )
                self.assertEqual(resultado, "uno dos")

                del H.REGISTRO["normalizar_texto"]
                autocarga = H.activar_herramientas_usuario(automaticas=True)
                self.assertIn("normalizar_texto", autocarga)
                self.assertNotIn("manual", H.REGISTRO)
                self.assertEqual(
                    H.ejecutar("normalizar_texto", {"texto": "tres   cuatro"}),
                    "tres cuatro",
                )
                activacion_manual = H.activar_herramientas_usuario()
                self.assertIn("manual", activacion_manual)
                self.assertEqual(H.ejecutar("manual", {}), "manual")

    def test_herramienta_rechaza_codigo_ejecutable_fuera_de_la_funcion(self):
        with TemporaryDirectory() as temporal:
            with patch.object(herramientas_mod, "USER_TOOLS", Path(temporal)):
                resultado = H.crear_herramienta(
                    "normalizar_texto",
                    "Normaliza texto.",
                    'print("efecto al cargar")\n'
                    'def normalizar_texto(texto):\n'
                    '    return texto',
                )
        self.assertIn("solo puede contener definiciones de funciones", resultado)

    def test_comando_confirmar_activa_herramientas_desde_el_chat(self):
        salida = StringIO()
        with (
            patch("builtins.input", side_effect=["/confirmar", "/salir"]),
            patch("rubi.semilla", return_value=[]),
            patch.object(rubi.presencia, "iniciar_sesion"),
            patch.object(rubi.presencia, "registrar_interaccion"),
            patch.object(rubi.presencia, "cerrar_sesion"),
            patch.object(H, "activar_herramientas_usuario", return_value="Activada: ejemplo") as activar,
            redirect_stdout(salida),
        ):
            rubi.chat_loop()
        activar.assert_called_once_with()
        self.assertIn("Activada: ejemplo", salida.getvalue())

    def test_comandos_de_memoria_exigen_confirmacion_para_borrado_total(self):
        salida = StringIO()
        with (
            patch("builtins.input", side_effect=[
                "/memoria", "/borrar", "/borrar todo", "/salir"
            ]),
            patch("rubi.semilla", return_value=[]),
            patch.object(rubi.presencia, "iniciar_sesion"),
            patch.object(rubi.presencia, "registrar_interaccion"),
            patch.object(rubi.presencia, "cerrar_sesion"),
            patch.object(
                H,
                "memoria",
                side_effect=["Nota guardada.", "Memoria borrada (1 notas)."],
            ) as memoria,
            redirect_stdout(salida),
        ):
            rubi.chat_loop()

        self.assertEqual(memoria.call_count, 2)
        memoria.assert_any_call(accion="leer")
        memoria.assert_any_call(accion="borrar_todo", confirmar="si")
        self.assertIn("escribe /borrar todo", salida.getvalue())
        self.assertIn("Memoria borrada", salida.getvalue())

    def test_comando_calendario_muestra_eventos_y_ruta_local(self):
        salida = StringIO()
        with (
            patch("builtins.input", side_effect=["/calendario", "/salir"]),
            patch("rubi.semilla", return_value=[]),
            patch.object(rubi.presencia, "iniciar_sesion"),
            patch.object(rubi.presencia, "registrar_interaccion"),
            patch.object(rubi.presencia, "cerrar_sesion"),
            patch.object(
                H,
                "calendario",
                side_effect=["Cita de prueba", "Calendario local: C:/Rubi/calendario.json"],
            ) as calendario,
            redirect_stdout(salida),
        ):
            rubi.chat_loop()

        self.assertEqual(calendario.call_count, 2)
        calendario.assert_any_call(accion="listar")
        calendario.assert_any_call(accion="ruta")
        self.assertIn("Cita de prueba", salida.getvalue())
        self.assertIn("calendario.json", salida.getvalue())

    def test_comandos_proactividad_y_avisos_muestran_estado_e_historial(self):
        salida = StringIO()
        with (
            patch(
                "builtins.input",
                side_effect=[
                    "/proactividad",
                    "/avisos",
                    "/actividad",
                    "/rutinas",
                    "/salir",
                ],
            ),
            patch("rubi.semilla", return_value=[]),
            patch.object(rubi.presencia, "iniciar_sesion"),
            patch.object(rubi.presencia, "registrar_interaccion"),
            patch.object(rubi.presencia, "cerrar_sesion"),
            patch.object(
                rubi.proactividad,
                "mostrar_configuracion",
                return_value="Proactividad local: activa",
            ) as mostrar,
            patch.object(
                rubi.proactividad,
                "historial_avisos",
                return_value="2026-12-01 09:00 | Notificado: Cita",
            ) as historial,
            patch.object(
                rubi.proactividad,
                "historial_actividad",
                return_value="2026-12-01 09:00 | Aplicación: editor",
            ) as actividad,
            patch.object(
                rubi.rutinas,
                "estado_rutinas",
                return_value="Rutinas locales: descanso y agua",
            ) as rutinas,
            redirect_stdout(salida),
        ):
            rubi.chat_loop()

        mostrar.assert_called_once_with()
        historial.assert_called_once_with()
        actividad.assert_called_once_with()
        rutinas.assert_called_once_with()
        self.assertIn("Proactividad local: activa", salida.getvalue())
        self.assertIn("Notificado: Cita", salida.getvalue())
        self.assertIn("Aplicación: editor", salida.getvalue())
        self.assertIn("Rutinas locales: descanso y agua", salida.getvalue())

    def test_main_puede_iniciar_el_servicio_de_recordatorios(self):
        with patch(
            "rubi_core.servicio.ejecutar_servicio", return_value=0
        ) as servicio:
            resultado = rubi.main(["--servicio"])

        self.assertEqual(resultado, 0)
        servicio.assert_called_once_with()

    def test_contexto_temporal_se_actualiza_antes_de_cada_decision(self):
        respuestas = iter([
            '{"kind":"next","tool":"hora","args":{}}',
            '{"kind":"chat","reply":"Son las ocho."}',
        ])
        tiempos = iter(["08:00", "08:01"])
        prompts = []

        def responder(mensajes):
            prompts.append(mensajes[0]["content"])
            return next(respuestas)

        with (
            patch.object(agent, "llamar", side_effect=responder),
            patch.object(
                agent,
                "reflexionar_sobre_plan",
                side_effect=lambda _mensajes, plan: plan,
            ),
            patch.object(
                agent,
                "_ejecutar_herramienta",
                return_value="08:00 local",
            ),
            patch.object(
                agent.presencia,
                "contexto_temporal",
                side_effect=lambda: next(tiempos),
            ),
        ):
            respuesta, _usadas = agent.procesar_mensaje(
                "¿Qué hora es?", max_iter=2, base=H.BASE
            )

        self.assertEqual(respuesta, "Son las ocho.")
        self.assertIn("CONTEXTO TEMPORAL LOCAL:\n08:00", prompts[0])
        self.assertIn("CONTEXTO TEMPORAL LOCAL:\n08:01", prompts[1])

    def test_extrae_objetivo_apertura_con_tilde_y_faltas(self):
        self.assertTrue(rubi._objetivo_es_apertura("abre Marvel Sanp"))
        self.assertEqual(rubi._extraer_objetivo_apertura("abre Marvel Sanp"), "Marvel Sanp")

    def test_extrae_plan_json(self):
        plan = rubi._extraer_json(
            '```json\n{"kind":"task","objective":"abrir","steps":'
            '[{"tool":"buscar_ejecutable","args":{"nombre":"Marvel Snap"}}]}\n```'
        )
        self.assertEqual(plan["kind"], "task")
        self.assertEqual(plan["steps"][0]["tool"], "buscar_ejecutable")

    def test_apertura_busca_antes_de_abrir(self):
        ruta = "D:/Juegos/MARVEL SNAP/SNAP.exe"
        respuestas_modelo = iter([
            '{"kind":"task","objective":"abrir","steps":[{"tool":"abrir",'
            '"args":{"objetivo":"D:/ruta-inventada.exe"}}]}',
            '{"kind":"chat","reply":"Aplicación abierta, señor."}',
        ])
        resultados = iter([
            "Ruta encontrada: " + ruta,
            "Proceso iniciado (PID 456): " + ruta,
        ])
        plan = {
            "kind": "task",
            "objective": "abrir",
            "steps": [{"tool": "abrir", "args": {"objetivo": ruta}}],
        }
        with (
            patch.object(agent, "llamar", side_effect=lambda _mensajes: next(respuestas_modelo)),
            patch.object(agent, "reflexionar_sobre_plan", return_value=plan),
            patch.object(agent, "_ejecutar_herramienta", side_effect=lambda *_a, **_k: next(resultados)) as ejecutar,
        ):
            salida, usadas = agent.procesar_mensaje("abre Marvel Sanp", base=H.BASE)
        self.assertIn("Aplicación abierta", salida)
        self.assertEqual(ejecutar.call_args_list[0].args[0], "buscar_ejecutable")
        self.assertEqual(ejecutar.call_args_list[1].args[0], "abrir")
        self.assertEqual(ejecutar.call_args_list[1].args[1]["objetivo"], ruta)
        self.assertEqual(len(usadas), 2)

    def test_no_afirma_que_abrio_si_el_modelo_omite_la_herramienta_abrir(self):
        ruta = "D:/Aplicaciones/Editor/Editor.exe"
        llamadas = []
        traza = []

        def ejecutar(nombre, argumentos, contexto=""):
            llamadas.append((nombre, argumentos))
            if nombre == "buscar_ejecutable":
                return "Ruta encontrada: " + ruta
            return "Proceso iniciado (PID 1234): " + ruta

        with (
            patch.object(
                agent,
                "llamar",
                return_value='{"kind":"chat","reply":"Listo, ya abrí la aplicación."}',
            ),
            patch.object(
                agent,
                "reflexionar_sobre_plan",
                return_value={
                    "kind": "chat",
                    "reply": "Listo, ya abrí la aplicación.",
                },
            ),
            patch.object(agent, "_ejecutar_herramienta", side_effect=ejecutar),
        ):
            salida, usadas = agent.procesar_mensaje(
                "abre Editor",
                base=H.BASE,
                on_tool_result=lambda *resultado: traza.append(resultado),
            )

        self.assertIn(("abrir", {"objetivo": ruta}), llamadas)
        self.assertIn("ya abrí", salida)
        self.assertEqual(len(usadas), 2)
        self.assertEqual(
            [registro[0].split("(", 1)[0] for registro in traza],
            ["buscar_ejecutable", "abrir"],
        )
        self.assertTrue(all(registro[2] for registro in traza))

    def test_no_confirma_apertura_si_falla_el_inicio_del_proceso(self):
        ruta = "D:/Aplicaciones/Editor/Editor.exe"
        afirmacion = {
            "kind": "chat",
            "reply": "La aplicación ya está abierta.",
        }

        def ejecutar(nombre, argumentos, contexto=""):
            if nombre == "buscar_ejecutable":
                return "Ruta encontrada: " + ruta
            return "Error: no pude iniciar el proceso."

        with (
            patch.object(
                agent,
                "llamar",
                return_value='{"kind":"chat","reply":"La aplicación ya está abierta."}',
            ),
            patch.object(agent, "reflexionar_sobre_plan", return_value=afirmacion),
            patch.object(
                agent,
                "clasificar_necesidad_herramientas",
                return_value=afirmacion,
            ),
            patch.object(agent, "_ejecutar_herramienta", side_effect=ejecutar),
        ):
            salida, _usadas = agent.procesar_mensaje(
                "abre Editor", max_iter=3, base=H.BASE
            )

        self.assertIn("No pude confirmar que se abriera Editor", salida)
        self.assertNotIn("La aplicación ya está abierta", salida)

    def test_no_abre_un_objetivo_sin_ruta_confirmada(self):
        plan = {
            "kind": "task",
            "objective": "abrir",
            "steps": [{"tool": "abrir", "args": {"objetivo": "NotARealApp"}}],
        }
        with (
            patch.object(
                agent, "llamar",
                return_value='{"kind":"task","steps":[{"tool":"abrir",'
                '"args":{"objetivo":"NotARealApp"}}]}',
            ),
            patch.object(agent, "reflexionar_sobre_plan", return_value=plan),
            patch.object(
                agent, "_ejecutar_herramienta",
                return_value="Error: no executable matched 'NotARealApp'.",
            ) as ejecutar,
        ):
            salida, usadas = agent.procesar_mensaje(
                "abre NotARealApp", max_iter=1, base=H.BASE
            )
        ejecutar.assert_called_once_with(
            "buscar_ejecutable",
            {"nombre": "NotARealApp"},
            contexto="abre NotARealApp",
        )
        self.assertEqual(usadas, ['buscar_ejecutable({"nombre": "NotARealApp"})'])
        self.assertIn("No pude confirmar que se abriera", salida)

    def test_reproducir_archivo_reciente_usa_ruta_encontrada(self):
        ruta = "C:/Users/test/Downloads/cancion.wav"
        respuestas = iter([
            '{"kind":"task","objective":"reproducir audio","steps":['
            '{"tool":"buscar_archivos","args":{"consulta":"",'
            '"ubicacion":"Descargas","tipo":"audio","alcance":"usuario",'
            '"limite":1}}]}',
            '{"kind":"task","objective":"reproducir audio","steps":['
            '{"tool":"abrir","args":{"objetivo":"C:/ruta-inventada.wav"}}]}',
            '{"kind":"chat","reply":"Ya está reproduciendo el audio más reciente."}',
        ])
        plan = {
            "kind": "task",
            "objective": "reproducir audio",
            "steps": [{
                "tool": "buscar_archivos",
                "args": {
                    "consulta": "",
                    "ubicacion": "Descargas",
                    "tipo": "audio",
                    "alcance": "usuario",
                    "limite": 1,
                },
            }],
        }
        plan_abrir = {
            "kind": "task",
            "objective": "reproducir audio",
            "steps": [{
                "tool": "abrir",
                "args": {"objetivo": "C:/ruta-inventada.wav"},
            }],
        }
        llamadas = []

        def ejecutar(nombre, argumentos, contexto=""):
            llamadas.append((nombre, argumentos))
            if nombre == "buscar_archivos":
                return "Ruta encontrada: " + ruta
            if nombre == "abrir":
                return "Audio abierto: " + argumentos["objetivo"]
            return "Error: no se esperaba " + nombre

        with (
            patch.object(agent, "llamar", side_effect=lambda _mensajes: next(respuestas)),
            patch.object(
                agent,
                "reflexionar_sobre_plan",
                side_effect=[plan, plan_abrir],
            ),
            patch.object(agent, "_ejecutar_herramienta", side_effect=ejecutar),
        ):
            salida, usadas = agent.procesar_mensaje(
                "reproduce el audio más reciente en descargas", base=H.BASE
            )
        self.assertEqual(
            [nombre for nombre, _ in llamadas],
            ["buscar_archivos", "abrir"],
        )
        self.assertEqual(llamadas[1][1]["objetivo"], ruta)
        self.assertEqual(len(usadas), 2)
        self.assertIn("reproduciendo", salida)

    def test_busqueda_local_fallida_se_amplia_a_todo_el_equipo(self):
        ruta = "D:/Media/cancion.wav"
        planes_revision = iter([
            {
                "kind": "task",
                "objective": "buscar audio",
                "steps": [{
                    "tool": "buscar_archivos",
                    "args": {
                        "consulta": "",
                        "ubicacion": "Descargas",
                        "tipo": "audio",
                        "alcance": "usuario",
                        "limite": 1,
                    },
                }],
            },
            {
                "kind": "task",
                "objective": "buscar audio",
                "steps": [{
                    "tool": "buscar_archivos",
                    "args": {
                        "consulta": "",
                        "ubicacion": "Descargas",
                        "tipo": "audio",
                        "alcance": "equipo",
                        "limite": 1,
                    },
                }],
            },
            {
                "kind": "task",
                "objective": "buscar audio",
                "steps": [{
                    "tool": "abrir",
                    "args": {"objetivo": "D:/ruta-inventada.wav"},
                }],
            },
        ])
        respuestas = iter([
            '{"kind":"task","steps":[{"tool":"buscar_archivos","args":'
            '{"consulta":"","ubicacion":"Descargas","tipo":"audio",'
            '"alcance":"usuario","limite":1}}]}',
            '{"kind":"task","steps":[{"tool":"buscar_archivos","args":'
            '{"consulta":"","ubicacion":"Descargas","tipo":"audio",'
            '"alcance":"equipo","limite":1}}]}',
            '{"kind":"task","steps":[{"tool":"abrir","args":'
            '{"objetivo":"D:/ruta-inventada.wav"}}]}',
            '{"kind":"chat","reply":"Ya encontré y abrí el audio."}',
        ])
        llamadas = []
        def ejecutar(nombre, argumentos, contexto=""):
            llamadas.append((nombre, argumentos))
            if argumentos.get("alcance") == "usuario":
                return "Error: no encontré audio en Descargas."
            if nombre == "buscar_archivos":
                return "Ruta encontrada: " + ruta
            if nombre == "abrir":
                return "Audio abierto: " + argumentos["objetivo"]
            return "Error: herramienta no esperada."

        with (
            patch.object(agent, "llamar", side_effect=lambda _mensajes: next(respuestas)),
            patch.object(
                agent, "reflexionar_sobre_plan",
                side_effect=lambda *_args: next(planes_revision),
            ),
            patch.object(agent, "_ejecutar_herramienta", side_effect=ejecutar),
        ):
            salida, usadas = agent.procesar_mensaje(
                "reproduce el audio más reciente en descargas", base=H.BASE
            )
        self.assertEqual(
            [argumentos.get("alcance") for nombre, argumentos in llamadas[:2]],
            ["usuario", "equipo"],
        )
        self.assertEqual(llamadas[2][1]["objetivo"], ruta)
        self.assertEqual(len(usadas), 3)
        self.assertIn("abrí", salida)

    def test_terminal_fallido_se_recupera_busqueda_y_apertura(self):
        ruta = "C:/Users/test/Downloads/cancion.wav"
        planes = iter([
            {
                "kind": "task",
                "objective": "reproducir audio",
                "steps": [{
                    "tool": "terminal",
                    "args": {"comando": "play_audio_latest_download()"},
                }],
            },
            {
                "kind": "task",
                "objective": "reproducir audio",
                "steps": [{
                    "tool": "buscar_archivos",
                    "args": {
                        "consulta": "",
                        "ubicacion": "Descargas",
                        "tipo": "audio",
                        "alcance": "equipo",
                        "limite": 1,
                    },
                }],
            },
            {
                "kind": "task",
                "objective": "reproducir audio",
                "steps": [{
                    "tool": "abrir",
                    "args": {"objetivo": "C:/ruta-inventada.wav"},
                }],
            },
        ])
        respuestas = iter([
            '{"kind":"task","steps":[{"tool":"terminal","args":'
            '{"comando":"play_audio_latest_download()"}}]}',
            '{"kind":"task","steps":[{"tool":"buscar_archivos","args":'
            '{"consulta":"","ubicacion":"Descargas","tipo":"audio",'
            '"alcance":"equipo","limite":1}}]}',
            '{"kind":"task","steps":[{"tool":"abrir","args":'
            '{"objetivo":"C:/ruta-inventada.wav"}}]}',
            '{"kind":"chat","reply":"Ya está reproduciendo el audio más reciente."}',
        ])
        llamadas = []
        traza = []

        def ejecutar(nombre, argumentos, contexto=""):
            llamadas.append((nombre, argumentos))
            if nombre == "terminal":
                return "Terminal (código 1): función no reconocida"
            if nombre == "buscar_archivos":
                return "Ruta encontrada: " + ruta
            if nombre == "abrir":
                return "Audio abierto: " + argumentos["objetivo"]
            return "Error: no se esperaba " + nombre

        with (
            patch.object(agent, "llamar", side_effect=lambda _mensajes: next(respuestas)),
            patch.object(
                agent, "reflexionar_sobre_plan",
                side_effect=lambda *_args: next(planes),
            ),
            patch.object(agent, "_ejecutar_herramienta", side_effect=ejecutar),
        ):
            salida, usadas = agent.procesar_mensaje(
                "reproduce el audio más reciente en descargas",
                base=H.BASE,
                on_tool_result=lambda llamada, resultado, exitosa: traza.append(
                    (llamada, resultado, exitosa)
                ),
            )
        self.assertEqual(
            [nombre for nombre, _ in llamadas],
            ["terminal", "buscar_archivos", "abrir"],
        )
        self.assertEqual(llamadas[2][1]["objetivo"], ruta)
        self.assertEqual(len(usadas), 3)
        self.assertIn("reproduciendo", salida)
        self.assertEqual(len(traza), 3)
        self.assertFalse(traza[0][2])
        self.assertIn(ruta, traza[1][1])
        self.assertTrue(traza[2][2])

    def test_error_de_terminal_se_considera_fallo_de_herramienta(self):
        self.assertTrue(agent._resultado_es_error(
            "Terminal (código 1): 'play_audio_latest_download' no se reconoce"
        ))
        self.assertTrue(agent._resultado_es_error("Terminal (código 0):"))
        self.assertTrue(agent._resultado_es_error(""))
        self.assertTrue(agent._resultado_es_error(None))
        self.assertTrue(agent._resultado_es_error("Búsqueda parcial: resultado provisional"))

    def test_salida_vacia_de_herramienta_dispara_una_alternativa(self):
        plan_hora = {
            "kind": "task",
            "steps": [{"tool": "hora", "args": {}}],
        }
        plan_web = {
            "kind": "task",
            "steps": [{
                "tool": "buscar_web",
                "args": {"consulta": "hora actual"},
            }],
        }
        respuestas = iter([
            '{"kind":"task","steps":[{"tool":"hora","args":{}}]}',
            '{"kind":"task","steps":[{"tool":"buscar_web",'
            '"args":{"consulta":"hora actual"}}]}',
            '{"kind":"chat","reply":"Encontré una alternativa."}',
        ])
        planes = iter([plan_hora, plan_web])
        llamadas = []
        prompts = []

        def responder(mensajes):
            prompts.append(list(mensajes))
            return next(respuestas)

        def ejecutar(nombre, argumentos, contexto=""):
            llamadas.append(nombre)
            if nombre == "hora":
                return ""
            return "Resultado de búsqueda: información actual."

        with (
            patch.object(agent, "llamar", side_effect=responder),
            patch.object(
                agent,
                "reflexionar_sobre_plan",
                side_effect=lambda *_args: next(planes),
            ),
            patch.object(agent, "_ejecutar_herramienta", side_effect=ejecutar),
        ):
            salida, usadas = agent.procesar_mensaje(
                "¿qué hora es?",
                base=H.BASE,
            )

        self.assertEqual(llamadas, ["hora", "buscar_web"])
        self.assertEqual(len(usadas), 2)
        self.assertEqual(salida, "Encontré una alternativa.")
        self.assertIn(
            "FALLO O INFORMACIÓN INCOMPLETA de hora",
            prompts[1][-1]["content"],
        )

    def test_busqueda_parcial_puede_reformular_consulta_por_contexto(self):
        consulta_original = "Que esta pasando con envidia y su jefe"
        plan_original = {
            "kind": "task",
            "steps": [{
                "tool": "buscar_web",
                "args": {"consulta": consulta_original},
            }],
        }
        plan_reformulado = {
            "kind": "task",
            "steps": [{
                "tool": "buscar_web",
                "args": {"consulta": "Nvidia CEO latest news"},
            }],
        }
        planes = iter([plan_original, plan_reformulado])
        respuestas = iter([
            json.dumps(plan_original, ensure_ascii=False),
            json.dumps(plan_reformulado, ensure_ascii=False),
            '{"kind":"chat","reply":"Encontré resultados para revisar."}',
        ])
        prompts = []
        llamadas = []

        def responder(mensajes):
            prompts.append(list(mensajes))
            return next(respuestas)

        def ejecutar(nombre, argumentos, contexto=""):
            llamadas.append((nombre, dict(argumentos)))
            if len(llamadas) == 1:
                return (
                    "Búsqueda parcial: solo coincidió literalmente "
                    "'envidia'; revisa la intención original."
                )
            return "Resultados de noticias sobre Nvidia y su director ejecutivo."

        with (
            patch.object(agent, "llamar", side_effect=responder),
            patch.object(
                agent,
                "reflexionar_sobre_plan",
                side_effect=lambda *_args: next(planes),
            ),
            patch.object(agent, "_ejecutar_herramienta", side_effect=ejecutar),
            patch.object(
                agent,
                "clasificar_necesidad_herramientas",
                return_value={
                    "kind": "chat",
                    "reply": "Encontré resultados para revisar.",
                },
            ),
        ):
            salida, usadas = agent.procesar_mensaje(
                consulta_original,
                base=H.BASE,
                max_iter=3,
            )

        self.assertEqual([nombre for nombre, _ in llamadas], ["buscar_web"] * 2)
        self.assertEqual(
            [argumentos["consulta"] for _, argumentos in llamadas],
            [consulta_original, "Nvidia CEO latest news"],
        )
        self.assertIn("término parece mal escrito", prompts[1][-1]["content"])
        self.assertEqual(len(usadas), 2)
        self.assertEqual(salida, "Encontré resultados para revisar.")

    def test_salida_vacia_de_accion_verifica_estado_antes_de_repetir(self):
        plan_cerrar = {
            "kind": "task",
            "steps": [{
                "tool": "procesos",
                "args": {
                    "accion": "cerrar",
                    "consulta": "Fracture Field",
                    "pid": 36496,
                },
            }],
        }
        plan_verificar = {
            "kind": "task",
            "steps": [{
                "tool": "procesos",
                "args": {
                    "accion": "buscar",
                    "consulta": "Fracture Field",
                },
            }],
        }
        respuestas = iter([
            '{"kind":"task","steps":[{"tool":"procesos","args":'
            '{"accion":"cerrar","consulta":"Fracture Field","pid":36496}}]}',
            '{"kind":"task","steps":[{"tool":"procesos","args":'
            '{"accion":"buscar","consulta":"Fracture Field"}}]}',
            '{"kind":"chat","reply":"Fracture Field está cerrado."}',
        ])
        planes = iter([plan_cerrar, plan_verificar])
        acciones = []

        def ejecutar(nombre, argumentos, contexto=""):
            acciones.append(argumentos["accion"])
            return (
                ""
                if argumentos["accion"] == "cerrar"
                else "No se encontró un proceso coincidente."
            )

        with (
            patch.object(agent, "llamar", side_effect=lambda _mensajes: next(respuestas)),
            patch.object(
                agent,
                "reflexionar_sobre_plan",
                side_effect=lambda *_args: next(planes),
            ),
            patch.object(agent, "_ejecutar_herramienta", side_effect=ejecutar),
        ):
            salida, usadas = agent.procesar_mensaje(
                "Cierra Fracture Field",
                base=H.BASE,
            )

        self.assertEqual(acciones, ["cerrar", "buscar"])
        self.assertEqual(len(usadas), 2)
        self.assertEqual(salida, "Fracture Field está cerrado.")

    def test_lectura_determinista_sin_respuesta_se_reintenta_una_vez(self):
        casos = [
            ("dime la hora actual", "hora", {}, "18:10"),
            (
                "calcula 2 mas 2",
                "calcular",
                {"expresion": "2 + 2"},
                "Resultado: 4",
            ),
        ]
        for mensaje, herramienta, argumentos, respuesta_herramienta in casos:
            with self.subTest(herramienta=herramienta):
                plan = {
                    "kind": "task",
                    "steps": [{
                        "tool": herramienta,
                        "args": argumentos,
                    }],
                }
                respuestas_modelo = iter([
                    json.dumps(plan),
                    '{"kind":"chat","reply":"Consulta completada."}',
                ])
                resultados = iter(["", respuesta_herramienta])
                with (
                    patch.object(
                        agent,
                        "llamar",
                        side_effect=lambda _mensajes: next(respuestas_modelo),
                    ),
                    patch.object(
                        agent,
                        "reflexionar_sobre_plan",
                        return_value=plan,
                    ),
                    patch.object(
                        agent,
                        "_ejecutar_herramienta",
                        side_effect=lambda *_args, **_kwargs: next(resultados),
                    ) as ejecutar,
                ):
                    salida, usadas = agent.procesar_mensaje(
                        mensaje,
                        base=H.BASE,
                    )

                self.assertEqual(ejecutar.call_count, 2)
                self.assertEqual(len(usadas), 2)
                self.assertEqual(salida, "Consulta completada.")

    def test_no_acepta_un_si_tras_agotar_recuperacion_sin_respuesta(self):
        plan = {
            "kind": "task",
            "steps": [{"tool": "hora", "args": {}}],
        }
        chat_prometiendo = {
            "kind": "chat",
            "reply": "Sí, ya quedó.",
        }
        respuestas = iter([
            '{"kind":"task","steps":[{"tool":"hora","args":{}}]}',
            '{"kind":"chat","reply":"Sí, ya quedó."}',
            '{"kind":"chat","reply":"Claro, ya está."}',
            '{"kind":"chat","reply":"Listo."}',
        ])
        revisiones = iter([
            plan,
            chat_prometiendo,
            chat_prometiendo,
            chat_prometiendo,
        ])
        with (
            patch.object(agent, "llamar", side_effect=lambda _mensajes: next(respuestas)),
            patch.object(
                agent,
                "reflexionar_sobre_plan",
                side_effect=lambda *_args: next(revisiones),
            ),
            patch.object(agent, "_ejecutar_herramienta", return_value=""),
        ):
            salida, usadas = agent.procesar_mensaje(
                "consulta el estado",
                base=H.BASE,
            )

        self.assertEqual(len(usadas), 1)
        self.assertIn("No pude completar ni verificar", salida)
        self.assertNotIn("Sí, ya quedó", salida)
        self.assertNotIn("Listo.", salida)

    def test_ciclo_ejecuta_un_paso_y_planifica_con_observacion(self):
        respuestas = iter([
            '{"kind":"task","objective":"tarea","steps":['
            '{"tool":"buscar_ejecutable","args":{"nombre":"Editor"}},'
            '{"tool":"abrir","args":{"objetivo":"ruta inventada"}}]}',
            '{"kind":"chat","reply":"Terminé."}',
        ])
        with (
            patch.object(agent, "llamar", side_effect=lambda _mensajes: next(respuestas)) as llamar,
            patch.object(
                agent,
                "reflexionar_sobre_plan",
                side_effect=lambda _mensajes, plan: plan,
            ) as revisar,
            patch.object(agent, "_ejecutar_herramienta", return_value="Ruta encontrada: C:/Editor.exe") as ejecutar,
        ):
            salida, usadas = agent.procesar_mensaje(
                "busca el editor y dime si existe", base=H.BASE
            )
        self.assertEqual(salida, "Terminé.")
        self.assertEqual(len(usadas), 1)
        revisar.assert_called_once()
        ejecutar.assert_called_once()
        self.assertIn("C:/Editor.exe", str(llamar.call_args_list[1].args[0]))

    def test_reflexion_reduce_plan_a_un_siguiente_paso(self):
        salida_modelo = (
            '{"kind":"task","objective":"buscar y abrir","review_note":"La ruta '
            'debe obtenerse antes de abrirla.","steps":['
            '{"tool":"buscar_ejecutable","args":{"nombre":"Editor"}},'
            '{"tool":"abrir","args":{"objetivo":"ruta"}}]}'
        )
        with patch.object(reflexion, "llamar", return_value=salida_modelo):
            plan = reflexion.reflexionar_sobre_plan(
                [{"role": "user", "content": "abre el editor"}],
                {"kind": "task", "objective": "abrir", "steps": []},
            )
        self.assertEqual(len(plan["steps"]), 1)
        self.assertEqual(plan["steps"][0]["tool"], "buscar_ejecutable")

    def test_reflexion_no_expone_metacomentario_en_chat(self):
        borrador = {
            "kind": "chat",
            "reply": "Hola, señor. ¿En qué puedo ayudarle?",
        }
        salida_modelo = (
            '{"kind":"chat","reply":"Según mis mensajes anteriores quieres que '
            'cierre el juego."}'
        )
        with patch.object(reflexion, "llamar", return_value=salida_modelo):
            respuesta = reflexion.reflexionar_sobre_plan(
                [{"role": "user", "content": "Saluda"}],
                borrador,
            )
        self.assertEqual(respuesta["reply"], borrador["reply"])

    def test_clasificador_rechaza_resumen_de_mensajes_anteriores(self):
        metacomentario = (
            '{"kind":"chat","reply":"Según mis mensajes anteriores quieres '
            'que cierre el juego."}'
        )
        with patch.object(reflexion, "llamar", return_value=metacomentario):
            decision = reflexion.clasificar_necesidad_herramientas(
                [{"role": "user", "content": "Cierra el juego"}],
            )

        self.assertIsNone(decision)

    def test_prompt_activo_no_repite_el_protocolo_heredado(self):
        prompt = agent.obtener_prompt_sistema(H.BASE)
        self.assertIn("Jonathan", prompt)
        self.assertIn(
            "amable, paciente, organizada, protectora, educada, honesta y proactiva",
            prompt,
        )
        self.assertIn(
            "distingue hechos comprobados, estimaciones e incertidumbre",
            prompt,
        )
        self.assertNotIn("sumisa", prompt)
        self.assertNotIn("Regla de oro", prompt)

    def test_plan_no_se_ejecuta_si_falla_la_reflexion(self):
        with (
            patch.object(
                agent,
                "llamar",
                return_value='{"kind":"task","steps":[{"tool":"hora","args":{}}]}',
            ),
            patch.object(agent, "reflexionar_sobre_plan", return_value=None),
            patch.object(
                agent,
                "clasificar_necesidad_herramientas",
                return_value=None,
            ),
            patch.object(agent, "_ejecutar_herramienta") as ejecutar,
        ):
            salida, usadas = agent.procesar_mensaje(
                "consulta el estado", base=H.BASE
            )
        self.assertIn("no alcancé a comprobarlo", salida.lower())
        self.assertEqual(usadas, [])
        ejecutar.assert_not_called()

    def test_reflexion_puede_convertir_respuesta_incompleta_en_tarea(self):
        respuestas = iter([
            '{"kind":"chat","reply":"La hora es [insertar la hora actual]."}',
            '{"kind":"chat","reply":"Son las 23:00."}',
        ])
        plan = {
            "kind": "task",
            "objective": "consultar hora actual",
            "steps": [{"tool": "hora", "args": {}}],
        }
        with (
            patch.object(agent, "llamar", side_effect=lambda _mensajes: next(respuestas)),
            patch.object(agent, "reflexionar_sobre_plan", return_value=plan),
            patch.object(agent, "_ejecutar_herramienta", return_value="23:00") as ejecutar,
        ):
            salida, usadas = agent.procesar_mensaje("¿qué hora es?", base=H.BASE)
        ejecutar.assert_called_once_with("hora", {}, contexto="¿qué hora es?")
        self.assertEqual(usadas, ['hora({})'])
        self.assertEqual(salida, "Son las 23:00.")

    def test_pregunta_hora_actual_invoca_herramienta_sin_consultar_modelo(self):
        trazas = []
        with (
            patch.object(agent, "llamar", side_effect=AssertionError("No debería llamar al modelo")),
            patch.object(agent, "_ejecutar_herramienta", return_value="Hoy es lunes, 15:00.") as ejecutar,
        ):
            salida, usadas = agent.procesar_mensaje(
                "¿Qué hora es ahora?",
                on_tool_result=lambda *traza: trazas.append(traza),
                base=H.BASE,
            )

        ejecutar.assert_called_once_with("hora", {}, contexto="¿Qué hora es ahora?")
        self.assertEqual(usadas, ["hora({})"])
        self.assertEqual(salida, "Hoy es lunes, 15:00.")
        self.assertEqual(trazas, [("hora({})", "Hoy es lunes, 15:00.", True)])

    def test_calculo_directo_invoca_calcular_y_registra_el_resultado(self):
        trazas = []
        with (
            patch.object(agent, "llamar", side_effect=AssertionError("No debería llamar al modelo")),
            patch.object(agent, "_ejecutar_herramienta", return_value="Resultado: 4") as ejecutar,
        ):
            salida, usadas = agent.procesar_mensaje(
                "calcula 2 mas 2",
                on_tool_result=lambda *traza: trazas.append(traza),
                base=H.BASE,
            )

        ejecutar.assert_called_once_with(
            "calcular",
            {"expresion": "2 + 2"},
            contexto="calcula 2 mas 2",
        )
        self.assertEqual(usadas, ['calcular({"expresion": "2 + 2"})'])
        self.assertEqual(salida, "Resultado: 4")
        self.assertEqual(
            trazas,
            [('calcular({"expresion": "2 + 2"})', "Resultado: 4", True)],
        )

    def test_borrador_chat_se_convierte_en_plan_semantico(self):
        respuestas_modelo = iter([
            '{"kind":"chat","reply":"Voy a comprobar si la aplicación sigue abierta."}',
            '{"kind":"chat","reply":"La cerré."}',
        ])
        plan_chat = {
            "kind": "chat",
            "reply": "Voy a comprobar si la aplicación sigue abierta.",
        }
        plan_herramienta = {
            "kind": "task",
            "steps": [{
                "tool": "procesos",
                "args": {
                    "accion": "cerrar",
                    "consulta": "Fracture Field",
                    "pid": 36496,
                },
            }],
        }
        respuesta_final = {"kind": "chat", "reply": "La cerré."}
        mensajes_modelo = []
        historial = [{
            "role": "assistant",
            "content": "Fracture Field está abierto.",
            "tools": [{
                "call": 'procesos({"accion":"buscar","consulta":"Fracture Field"})',
                "result": "Procesos encontrados: FractureField (PID 36496)",
                "succeeded": True,
            }],
        }]

        def responder(mensajes):
            mensajes_modelo.append(list(mensajes))
            return next(respuestas_modelo)

        with (
            patch.object(agent, "llamar", side_effect=responder),
            patch.object(agent, "reflexionar_sobre_plan", return_value=plan_chat),
            patch.object(
                agent,
                "clasificar_necesidad_herramientas",
                side_effect=[plan_herramienta, respuesta_final],
            ),
            patch.object(
                agent,
                "_ejecutar_herramienta",
                return_value="Proceso cerrado: FractureField (PID 36496).",
            ) as ejecutar,
        ):
            salida, usadas = agent.procesar_mensaje(
                "Mira si sigue abierto y, si sí, ciérralo",
                historial=historial,
                base=H.BASE,
            )

        self.assertEqual(salida, "La cerré.")
        self.assertEqual(len(usadas), 1)
        ejecutar.assert_called_once_with(
            "procesos",
            plan_herramienta["steps"][0]["args"],
            contexto="Mira si sigue abierto y, si sí, ciérralo",
        )
        self.assertIn(
            "Procesos encontrados: FractureField (PID 36496)",
            mensajes_modelo[0][1]["content"],
        )
        self.assertIn(
            "Proceso cerrado: FractureField (PID 36496).",
            mensajes_modelo[1][-1]["content"],
        )

    def test_revision_condicional_de_aplicacion_reintenta_y_ejecuta_herramienta(self):
        mensaje = (
            "revisa si fracture field esta abierto, "
            "si lo esta, cierralo"
        )
        respuesta_chat = {
            "kind": "chat",
            "reply": "Voy a revisar si está abierto y lo cerraré.",
        }
        plan_consulta = {
            "kind": "task",
            "steps": [{
                "tool": "procesos",
                "args": {
                    "accion": "buscar",
                    "consulta": "Fracture Field",
                },
            }],
        }
        plan_cierre = {
            "kind": "task",
            "steps": [{
                "tool": "procesos",
                "args": {
                    "accion": "cerrar",
                    "consulta": "Fracture Field",
                    "pid": 36496,
                },
            }],
        }
        respuesta_final = {
            "kind": "chat",
            "reply": "Fracture Field estaba abierto y se cerró.",
        }
        respuestas = iter([
            json.dumps(respuesta_chat),
            json.dumps(plan_cierre),
            json.dumps(respuesta_final),
        ])
        mensajes_modelo = []

        def responder(mensajes):
            mensajes_modelo.append(list(mensajes))
            return next(respuestas)

        with (
            patch.object(agent, "llamar", side_effect=responder),
            patch.object(
                agent,
                "reflexionar_sobre_plan",
                side_effect=[respuesta_chat, plan_cierre],
            ),
            patch.object(
                agent,
                "clasificar_necesidad_herramientas",
                side_effect=[plan_consulta, respuesta_final],
            ) as clasificar,
            patch.object(
                agent,
                "_ejecutar_herramienta",
                side_effect=[
                    "Procesos encontrados: FractureField (PID 36496)",
                    "Proceso cerrado: FractureField (PID 36496).",
                ],
            ) as ejecutar,
        ):
            salida, usadas = agent.procesar_mensaje(mensaje, base=H.BASE)

        self.assertEqual(
            ejecutar.call_args_list[0].args,
            ("procesos", plan_consulta["steps"][0]["args"]),
        )
        self.assertEqual(
            ejecutar.call_args_list[1].args,
            ("procesos", plan_cierre["steps"][0]["args"]),
        )
        self.assertEqual(len(usadas), 2)
        self.assertIn("Fracture Field estaba abierto y se cerró", salida)
        self.assertIn(
            "Procesos encontrados: FractureField (PID 36496)",
            mensajes_modelo[1][-1]["content"],
        )
        self.assertEqual(
            clasificar.call_args_list[0].args[0][-1]["content"],
            mensaje,
        )

    def test_revision_se_repite_despues_de_cada_resultado_de_herramienta(self):
        plan_busqueda = {
            "kind": "task",
            "steps": [{
                "tool": "procesos",
                "args": {"accion": "buscar", "consulta": "Fracture Field"},
            }],
        }
        plan_cierre = {
            "kind": "task",
            "steps": [{
                "tool": "procesos",
                "args": {
                    "accion": "cerrar",
                    "consulta": "Fracture Field",
                    "pid": 36496,
                },
            }],
        }
        respuesta_final = {"kind": "chat", "reply": "Ya está cerrado."}
        respuestas = iter([
            json.dumps(plan_busqueda),
            json.dumps(plan_cierre),
            json.dumps(respuesta_final),
        ])
        planes_revisados = []

        def revisar(_mensajes, borrador):
            planes_revisados.append(borrador)
            return borrador

        with (
            patch.object(agent, "llamar", side_effect=lambda _mensajes: next(respuestas)),
            patch.object(agent, "reflexionar_sobre_plan", side_effect=revisar),
            patch.object(
                agent,
                "clasificar_necesidad_herramientas",
                return_value=respuesta_final,
            ),
            patch.object(
                agent,
                "_ejecutar_herramienta",
                side_effect=[
                    "Procesos encontrados: FractureField (PID 36496)",
                    "Proceso cerrado: FractureField (PID 36496).",
                ],
            ) as ejecutar,
        ):
            salida, usadas = agent.procesar_mensaje(
                "Revisa si Fracture Field está abierto y ciérralo si lo está.",
                base=H.BASE,
            )

        self.assertEqual(ejecutar.call_count, 2)
        self.assertEqual(len(usadas), 2)
        self.assertEqual(
            [plan.get("kind") for plan in planes_revisados],
            ["task", "task"],
        )
        self.assertEqual(salida, "Ya está cerrado.")

    def test_accion_no_se_da_por_completada_si_solo_crea_herramienta(self):
        plan_creacion = {
            "kind": "task",
            "steps": [{
                "tool": "crear_herramienta",
                "args": {
                    "nombre": "cerrar_proceso",
                    "descripcion": "Cierra un proceso identificado por nombre.",
                    "codigo": "def cerrar_proceso(nombre):\n    return nombre",
                },
            }],
        }
        chat_falso = {"kind": "chat", "reply": "Ya cerré Editor."}
        respuestas = iter([
            json.dumps(plan_creacion),
            json.dumps(chat_falso),
            json.dumps(chat_falso),
        ])
        with (
            patch.object(agent, "llamar", side_effect=lambda _mensajes: next(respuestas)),
            patch.object(
                agent,
                "reflexionar_sobre_plan",
                side_effect=[plan_creacion, chat_falso],
            ),
            patch.object(
                agent,
                "_ejecutar_herramienta",
                return_value="Herramienta creada y activada: cerrar_proceso(nombre)",
            ) as ejecutar,
        ):
            salida, usadas = agent.procesar_mensaje(
                "Cierra Editor",
                base=H.BASE,
            )

        self.assertIn("pero no la ejecuté", salida)
        self.assertNotIn("Ya cerré Editor", salida)
        self.assertEqual(len(usadas), 1)
        ejecutar.assert_called_once()

    def test_accion_usa_herramienta_nueva_antes_de_confirmar_exito(self):
        plan_creacion = {
            "kind": "task",
            "steps": [{
                "tool": "crear_herramienta",
                "args": {
                    "nombre": "cerrar_proceso",
                    "descripcion": "Cierra un proceso identificado por nombre.",
                    "codigo": "def cerrar_proceso(nombre):\n    return nombre",
                },
            }],
        }
        plan_uso = {
            "kind": "task",
            "steps": [{
                "tool": "cerrar_proceso",
                "args": {"nombre": "Editor"},
            }],
        }
        respuestas = iter([
            json.dumps(plan_creacion),
            json.dumps(plan_uso),
            '{"kind":"chat","reply":"Editor se cerró correctamente."}',
        ])
        with (
            patch.object(agent, "llamar", side_effect=lambda _mensajes: next(respuestas)),
            patch.object(
                agent,
                "reflexionar_sobre_plan",
                side_effect=[plan_creacion, plan_uso],
            ),
            patch.object(
                agent,
                "_ejecutar_herramienta",
                side_effect=[
                    "Herramienta creada y activada: cerrar_proceso(nombre)",
                    "Proceso cerrado: Editor",
                ],
            ) as ejecutar,
        ):
            salida, usadas = agent.procesar_mensaje(
                "Cierra Editor",
                base=H.BASE,
            )

        self.assertIn("Editor se cerró correctamente", salida)
        self.assertEqual(len(usadas), 2)
        self.assertEqual(
            [llamada.args[0] for llamada in ejecutar.call_args_list],
            ["crear_herramienta", "cerrar_proceso"],
        )

    def test_revision_invalida_recurre_a_plan_semantico(self):
        respuestas_modelo = iter([
            '{"kind":"chat","reply":"Ya encontré el archivo."}',
            '{"kind":"chat","reply":"Encontré el archivo."}',
        ])
        plan = {
            "kind": "task",
            "steps": [{
                "tool": "buscar_archivos",
                "args": {
                    "consulta": "contrato.pdf",
                    "ubicacion": "Descargas",
                    "tipo": "archivo",
                    "alcance": "usuario",
                    "limite": 10,
                },
            }],
        }
        revisiones = iter([None])
        mensajes_modelo = []

        def responder(mensajes):
            mensajes_modelo.append(list(mensajes))
            return next(respuestas_modelo)

        with (
            patch.object(agent, "llamar", side_effect=responder),
            patch.object(
                agent,
                "reflexionar_sobre_plan",
                side_effect=lambda *_args: next(revisiones),
            ),
            patch.object(
                agent,
                "clasificar_necesidad_herramientas",
                side_effect=[
                    plan,
                    {"kind": "chat", "reply": "Encontré el archivo."},
                ],
            ),
            patch.object(
                agent,
                "_ejecutar_herramienta",
                return_value="Ruta encontrada: C:/Descargas/contrato.pdf",
            ) as ejecutar,
        ):
            salida, usadas = agent.procesar_mensaje(
                "Busca el archivo contrato.pdf",
                base=H.BASE,
            )

        ejecutar.assert_called_once_with(
            "buscar_archivos",
            {
                "consulta": "contrato.pdf",
                "ubicacion": "Descargas",
                "tipo": "archivo",
                "alcance": "usuario",
                "limite": 10,
            },
            contexto="Busca el archivo contrato.pdf",
        )
        self.assertEqual(len(usadas), 1)
        self.assertEqual(salida, "Encontré el archivo.")
        self.assertIn(
            "Ruta encontrada: C:/Descargas/contrato.pdf",
            mensajes_modelo[1][-1]["content"],
        )

    def test_promesa_chat_tras_revision_invalida_no_omite_la_clasificacion_final(self):
        respuestas_modelo = iter([
            '{"kind":"chat","reply":"Según mis mensajes anteriores quieres que '
            'cierre el juego."}',
            '{"kind":"chat","reply":"Editor se cerró."}',
        ])
        plan = {
            "kind": "task",
            "steps": [{
                "tool": "procesos",
                "args": {
                    "accion": "cerrar",
                    "consulta": "Editor",
                    "pid": 42,
                },
            }],
        }
        with (
            patch.object(agent, "llamar", side_effect=lambda _mensajes: next(respuestas_modelo)),
            patch.object(agent, "reflexionar_sobre_plan", return_value=None),
            patch.object(
                agent,
                "clasificar_necesidad_herramientas",
                side_effect=[
                    None,
                    plan,
                    {"kind": "chat", "reply": "Editor se cerró."},
                ],
            ) as clasificar,
            patch.object(
                agent,
                "_ejecutar_herramienta",
                return_value="Proceso cerrado: Editor (PID 42).",
            ) as ejecutar,
        ):
            salida, usadas = agent.procesar_mensaje(
                "Cierra Editor",
                base=H.BASE,
            )

        ejecutar.assert_called_once_with(
            "procesos",
            plan["steps"][0]["args"],
            contexto="Cierra Editor",
        )
        self.assertEqual(len(usadas), 1)
        self.assertEqual(salida, "Editor se cerró.")
        self.assertIn(
            "La clasificación anterior no produjo una respuesta final válida",
            "\n".join(
                mensaje["content"]
                for mensaje in clasificar.call_args_list[1].args[0]
            ),
        )

    def test_busqueda_fallida_dispara_una_herramienta_alternativa(self):
        respuestas_modelo = iter([
            '{"kind":"task","objective":"abrir","steps":[{"tool":"buscar_web",'
            '"args":{"consulta":"Editor oficial"}}]}',
            '{"kind":"chat","reply":"Encontré una alternativa útil."}',
        ])
        plan = {
            "kind": "task",
            "objective": "buscar alternativa",
            "steps": [{"tool": "buscar_web", "args": {"consulta": "Editor oficial"}}],
        }
        resultados = iter([
            "No encontré ninguna aplicación que coincida con 'Editor'.",
            "Resultados de búsqueda: editor y página oficial.",
        ])
        with (
            patch.object(agent, "llamar", side_effect=lambda _mensajes: next(respuestas_modelo)),
            patch.object(agent, "reflexionar_sobre_plan", return_value=plan),
            patch.object(agent, "_ejecutar_herramienta", side_effect=lambda *_a, **_k: next(resultados)) as ejecutar,
        ):
            salida, usadas = agent.procesar_mensaje("abre Editor", base=H.BASE)
        self.assertEqual([call.args[0] for call in ejecutar.call_args_list], [
            "buscar_ejecutable", "buscar_web",
        ])
        self.assertEqual(len(usadas), 2)
        self.assertEqual(salida, "Encontré una alternativa útil.")

    def test_no_cierra_con_un_chat_tras_un_fallo_recuperable(self):
        plan = {
            "kind": "task",
            "objective": "buscar una alternativa",
            "steps": [{"tool": "buscar_web", "args": {"consulta": "NotARealApp"}}],
        }
        respuestas_modelo = iter([
            '{"kind":"chat","reply":"No encontré la aplicación."}',
            '{"kind":"task","objective":"buscar una alternativa","steps":['
            '{"tool":"buscar_web","args":{"consulta":"NotARealApp"}}]}',
            '{"kind":"chat","reply":"Encontré información para continuar."}',
        ])
        respuestas_revision = iter([
            {"kind": "chat", "reply": "No encontré la aplicación."},
            plan,
        ])
        resultados = iter([
            "Error: no executable matched 'NotARealApp'.",
            "Search results: official information for NotARealApp.",
        ])
        mensajes_recibidos = []

        def responder_modelo(mensajes):
            mensajes_recibidos.append(list(mensajes))
            return next(respuestas_modelo)

        with (
            patch.object(
                agent, "llamar",
                side_effect=responder_modelo,
            ),
            patch.object(
                agent, "reflexionar_sobre_plan",
                side_effect=lambda *_args: next(respuestas_revision),
            ),
            patch.object(
                agent, "_ejecutar_herramienta",
                side_effect=lambda *_args, **_kwargs: next(resultados),
            ) as ejecutar,
        ):
            salida, usadas = agent.procesar_mensaje("abre NotARealApp", base=H.BASE)
        self.assertEqual([call.args[0] for call in ejecutar.call_args_list], [
            "buscar_ejecutable", "buscar_web",
        ])
        self.assertIn(
            "No respondas solo informando del fallo",
            mensajes_recibidos[1][-1]["content"],
        )
        self.assertEqual(len(usadas), 2)
        self.assertEqual(salida, "Encontré información para continuar.")

    def test_no_repite_llamada_idéntica_que_falló(self):
        plan = {
            "kind": "task",
            "objective": "consultar hora",
            "steps": [{"tool": "hora", "args": {}}],
        }
        respuestas_modelo = iter([
            '{"kind":"task","objective":"consultar hora","steps":'
            '[{"tool":"hora","args":{}}]}',
            '{"kind":"task","objective":"consultar hora","steps":'
            '[{"tool":"hora","args":{}}]}',
            '{"kind":"chat","reply":"No pude obtener la hora; ¿puede confirmarla?"}',
            '{"kind":"chat","reply":"No pude obtener la hora; ¿puede confirmarla?"}',
            '{"kind":"chat","reply":"No pude obtener la hora; ¿puede confirmarla?"}',
        ])
        respuestas_revision = iter([
            plan,
            plan,
            {"kind": "chat", "reply": "No pude obtener la hora; ¿puede confirmarla?"},
            {"kind": "chat", "reply": "No pude obtener la hora; ¿puede confirmarla?"},
            {"kind": "chat", "reply": "No pude obtener la hora; ¿puede confirmarla?"},
        ])
        with (
            patch.object(agent, "llamar", side_effect=lambda _mensajes: next(respuestas_modelo)),
            patch.object(
                agent, "reflexionar_sobre_plan",
                side_effect=lambda *_args: next(respuestas_revision),
            ),
            patch.object(agent, "_ejecutar_herramienta", return_value="Error: reloj no disponible") as ejecutar,
        ):
            salida, usadas = agent.procesar_mensaje("dime la hora", base=H.BASE)
        ejecutar.assert_called_once_with("hora", {}, contexto="dime la hora")
        self.assertEqual(usadas, ["hora({})"])
        self.assertIn("confirmarla", salida)


if __name__ == "__main__":
    unittest.main()
