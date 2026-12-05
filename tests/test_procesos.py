import unittest
from importlib import import_module
from subprocess import CompletedProcess
from types import SimpleNamespace
from unittest.mock import patch


modulo = import_module("herramientas.procesos")


class ProcesosTests(unittest.TestCase):
    def test_busqueda_usa_consulta_como_dato_y_devuelve_procesos(self):
        resultado_simulado = CompletedProcess(
            args=[],
            returncode=0,
            stdout="Procesos encontrados: FractureField (PID 36496)\n",
            stderr="",
        )
        entorno = SimpleNamespace(name="nt", environ={})
        with (
            patch.object(modulo, "os", entorno),
            patch.object(
                modulo.subprocess,
                "run",
                return_value=resultado_simulado,
            ) as ejecutar,
        ):
            resultado = modulo.procesos("buscar", "Fracture Field")

        self.assertIn("FractureField (PID 36496)", resultado)
        argumentos = ejecutar.call_args.args[0]
        self.assertEqual(argumentos[:3], [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
        ])
        self.assertEqual(
            ejecutar.call_args.kwargs["env"]["RUBI_PROCESS_QUERY"],
            "Fracture Field",
        )
        self.assertNotIn("Fracture Field", argumentos[-1])

    def test_cierre_exige_pid_confirmado(self):
        with patch.object(modulo.subprocess, "run") as ejecutar:
            resultado = modulo.procesos("cerrar", "Fracture Field")

        self.assertIn("proporciona el PID", resultado)
        ejecutar.assert_not_called()

    def test_cierre_usa_solicitud_normal_y_verifica_salida(self):
        resultado_simulado = CompletedProcess(
            args=[],
            returncode=0,
            stdout="Proceso cerrado: FractureField (PID 36496).\n",
            stderr="",
        )
        entorno = SimpleNamespace(name="nt", environ={})
        with (
            patch.object(modulo, "os", entorno),
            patch.object(
                modulo.subprocess,
                "run",
                return_value=resultado_simulado,
            ) as ejecutar,
        ):
            resultado = modulo.procesos(
                "cerrar",
                "Fracture Field",
                pid=36496,
            )

        self.assertEqual(
            resultado,
            "Proceso cerrado: FractureField (PID 36496).",
        )
        self.assertIn("CloseMainWindow", ejecutar.call_args.args[0][-1])
        self.assertIn("WaitForExit", ejecutar.call_args.args[0][-1])
        self.assertEqual(
            ejecutar.call_args.kwargs["env"]["RUBI_PROCESS_ID"],
            "36496",
        )


if __name__ == "__main__":
    unittest.main()
