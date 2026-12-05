"""Public API for Rubi numerical methods."""

__all__ = [
    # Registro
    "REGISTRO_METODOS",
    # Clasificación / extracción
    "clasificar", "extraer_pvi", "extraer_integral", "extraer_sistema",
    "extraer_raices", "extraer_interpolacion", "extraer_optimizacion",
    "extraer_errores",
    # Ejecución
    "ejecutar_metodo", "ejecutar_metodo_flex", "verificar",
    # Métodos numéricos
    "error_absoluto", "error_relativo", "redondeo", "truncamiento",
    "propagacion", "ieee754",
    "euler", "RK4", "adams_bashforth", "biseccion", "newton_raphson",
    "eliminacion_gaussiana", "factorizacion_lu", "jacobi", "gauss_seidel",
    "lagrange", "newton_diferencias_divididas", "minimos_cuadrados",
    "trapecio", "simpson", "diferencias_finitas", "gradiente_descendente",
    "algoritmos_geneticos",
]


from .catalogo import REGISTRO_METODOS
from .clasificacion import (
    clasificar,
    extraer_errores,
    extraer_integral,
    extraer_interpolacion,
    extraer_optimizacion,
    extraer_pvi,
    extraer_raices,
    extraer_sistema,
)
from .ejecucion import (
    RK4,
    adams_bashforth,
    algoritmos_geneticos,
    biseccion,
    diferencias_finitas,
    euler,
    ejecutar_metodo,
    ejecutar_metodo_flex,
    error_absoluto,
    error_relativo,
    eliminacion_gaussiana,
    factorizacion_lu,
    gauss_seidel,
    gradiente_descendente,
    ieee754,
    jacobi,
    lagrange,
    minimos_cuadrados,
    newton_diferencias_divididas,
    newton_raphson,
    propagacion,
    redondeo,
    simpson,
    trapecio,
    truncamiento,
    verificar,
)
