"""
Métodos numéricos para Rubi.
Paquete modular: cada método es un archivo independiente.
"""
import math
import re

# Public API exportada
__all__ = [
    "REGISTRO_METODOS",
    "clasificar",
    "extraer_pvi",
    "extraer_integral",
    "extraer_sistema",
    "extraer_raices",
    "extraer_interpolacion",
    "extraer_optimizacion",
    "extraer_errores",
    "ejecutar_metodo",
    "verificar",
    "ejecutar_metodo_flex",
    "error_absoluto",
    "error_relativo",
    "redondeo",
    "truncamiento",
    "propagacion",
    "ieee754",
    "euler",
    "RK4",
    "adams_bashforth",
    "biseccion",
    "newton_raphson",
    "eliminacion_gaussiana",
    "factorizacion_lu",
    "jacobi",
    "gauss_seidel",
    "lagrange",
    "newton_diferencias_divididas",
    "minimos_cuadrados",
    "trapecio",
    "simpson",
    "diferencias_finitas",
    "gradiente_descendente",
    "algoritmos_geneticos",
]

# ============================================================
# REGISTRO DE MÉTODOS
# ============================================================
REGISTRO_METODOS = {
    # --- Clasificación: PVI (Ecuaciones Diferenciales) ---
    "errores-y-punto-flotante": {
        "clase": "error-analisis",
        "firma": "error_absoluto(x_exacto, x_aprox), error_relativo(x_exacto, x_aprox), redondeo(valor, cifras), truncamiento(valor, cifras), propagacion(error_in, error_out), ieee754(decimales)",
        "cuando_aplica": "Cualquier problema que mencione error, redondeo, truncamiento, propagación de errores o IEEE 754.",
        "condiciones": "Hay que contar con un valor exacto y uno aproximado, o un valor decimal y su representación en binario.",
        "modos_fallo": "Si no se da el valor exacto no se puede calcular el error relativo; no se usan funciones no elementales.",
        "uso": "error_absoluto, error_relativo, redondeo, truncamiento, propagacion, ieee754",
    },
    "euler": {
        "clase": "pvi-euler",
        "firma": "euler(f, t0, y0, t_final, h, n_pasos=100)",
        "cuando_aplica": "Problema de valor inicial y' = f(t,y), con y(t0)=y0. Método explícito de 1er orden.",
        "condiciones": "h > 0, t_final > t0, función f continua. Estabilidad: h < 2/|λ| para y' = λy.",
        "modos_fallo": "h demasiado grande hace que el método diverja; acumulación de error en t largo.",
        "uso": "euler, RK4, adams-bashforth",
    },
    "rk4": {
        "clase": "pvi-rk4",
        "firma": "rk4(f, t0, y0, t_final, h, n_pasos=100)",
        "cuando_aplica": "Problema de valor inicial. Cuarto orden de Runge-Kutta, muy preciso para h pequeño.",
        "condiciones": "h > 0, t_final > t0. Más estable que Euler: se puede usar h más grande.",
        "modos_fallo": "Para t_final muy grande puede acumular error; no es estable para todos los problemas.",
        "uso": "euler, adams-bashforth",
    },
    "adams-bashforth": {
        "clase": "pvi-ab2",
        "firma": "adams_bashforth(f, t0, y0, t_final, h, n_pasos=100)",
        "cuando_aplica": "Problema de valor inicial. Adams-Bashforth de 2 pasos (orden 2), requiere arranque con Euler.",
        "condiciones": "h > 0, se necesita 1 paso de arranque (Euler). Estabilidad h < 2/|λ|.",
        "modos_fallo": "Si el paso de arranque falla el método entero falla. Requiere 2 valores anteriores.",
        "uso": "euler, rk4",
    },
    # --- Raíces de ecuaciones ---
    "biseccion": {
        "clase": "raices-biseccion",
        "firma": "biseccion(f, a, b, tol=1e-6, max_iter=100)",
        "cuándo_aplica": "Encontrar raíz de f(x)=0 en [a,b] cuando f es continua y f(a)*f(b) < 0.",
        "condiciones": "f continua en [a,b], f(a) y f(b) de signo opuesto (teorema del valor intermedio).",
        "modos_fallo": "Si f(a)*f(b) >= 0 no hay garantía de raíz en el intervalo; tolerancia demasiado pequeña puede exceder max_iter.",
        "uso": "newton-raphson",
    },
    "newton-raphson": {
        "clase": "raices-newton",
        "firma": "newton_raphson(f, df, x0, tol=1e-6, max_iter=100)",
        "cuándo_aplica": "Encontrar raíz de f(x)=0 con derivada conocida. Converge rápido cerca de la raíz.",
        "condiciones": "f derivable, f'(x0) ≠ 0 cerca de la raíz. Requiere derivada.",
        "modos_fallo": "Si f'(x0)=0 o cerca de ella la iteración diverge; si hay múltiples raíces puede surtir undecisión.",
        "uso": "biseccion",
    },
    # --- Sistemas lineales ---
    "eliminacion-gaussiana": {
        "clase": "sistemas-gaussiana",
        "firma": "eliminacion_gaussiana(A, b)",
        "cuándo_aplica": "Resolver sistema Ax=b con eliminación hacia adelante y sustitución hacia atrás.",
        "condiciones": "Matriz A invertible. Se recomienda pivoteo para evitar división por cero.",
        "modos_fallo": "Si la matriz es singular o casi singular, el método falla o da resultados inestables sin pivoteo.",
        "uso": "factorizacion-lu",
    },
    "factorizacion-lu": {
        "clase": "sistemas-lu",
        "firma": "factorizacion_lu(A)",
        "cuándo_aplica": "Factorizar A = L*U para resolver Ax=b de forma eficiente (múltiples RHS).",
        "condiciones": "Matriz A invertible. Si es singular, pivoteo parcial puede hacerlo estable.",
        "modos_fallo": "Si A es singular no se puede factorizar; numéricamente casi-singular da malos resultados.",
        "uso": "eliminacion-gaussiana",
    },
    "jacobi": {
        "clase": "sistemas-jacobi",
        "firma": "jacobi(A, b, x0=None, tol=1e-6, max_iter=100)",
        "cuándo_aplica": "Resolver sistema lineal Ax=b por iteración. Converge si A es diagonalmente dominante.",
        "condiciones": "A diagonalmente dominante, o al menos que el método converja (verificar ρ(B) < 1).",
        "modos_fallo": "Si A no es diagonalmente dominante el método puede diverger; no converge para todas las matrices.",
        "uso": "gauss-seidel",
    },
    "gauss-seidel": {
        "clase": "sistemas-gauss-seidel",
        "firma": "gauss_seidel(A, b, x0=None, tol=1e-6, max_iter=100)",
        "cuándo_aplica": "Resolver sistema lineal Ax=b por iteración; cada ecuación usa los valores más recientes.",
        "condiciones": "A diagonalizable con eigenvalores de B en (-1,1). Generalmente converge si A es diagonalmente dominante.",
        "modos_fallo": "Si la matriz no cumple las condiciones de convergencia el método diverge. Converge más rápido que Jacobi cuando converge.",
        "uso": "jacobi",
    },
    # --- Interpolación ---
    "lagrange": {
        "clase": "interpolacion-lagrange",
        "firma": "lagrange(puntos, x)",
        "cuándo_aplica": "Aproximar una función por un polinomio que pasa por los puntos dados.",
        "condiciones": "Puntos distintos (x_i distintos). Número de puntos >= 2.",
        "modos_fallo": "Con muchos puntos en un intervalo grande puede oscilar (efecto Runge).",
        "uso": "newton-diferencias-divididas",
    },
    "newton-diferencias-divididas": {
        "clase": "interpolacion-newton",
        "firma": "newton_diferencias_divididas(puntos, x)",
        "cuándo_aplica": "Interpolación por polinomio de Newton con diferencias divididas. Más eficiente que Lagrange para agregar puntos.",
        "condiciones": "Puntos distintos (x_i distintos).",
        "modos_fallo": "Con muchos puntos puede oscilar (efecto Runge), igual que Lagrange.",
        "uso": "lagrange",
    },
    # --- Ajuste de curvas ---
    "minimos-cuadrados": {
        "clase": "ajuste-minimos-cuadrados",
        "firma": "minimos_cuadrados(x, y, grado=1)",
        "cuándo_aplica": "Ajustar una curva a datos usando mínimos cuadrados (regresión).",
        "condiciones": "Datos (x,y) con al menos grado+1 puntos. Grado >= 1.",
        "modos_fallo": "Si hay pocos puntos en relación al grado, el sistema es singular. Sobreajuste con grado alto.",
        "uso": "lagrange",
    },
    # --- Integración numérica ---
    "trapecio": {
        "clase": "integral-trapecio",
        "firma": "trapecio(f, a, b, n=100)",
        "cuándo_aplica": "Integrar numéricamente f(x) de a a b usando la regla del trapecio simple y compuesto.",
        "condiciones": "f integrable en [a,b]. n >= 2.",
        "modos_fallo": "Si n es pequeño el error es grande. No es preciso para funciones con vibraciones rápidas.",
        "uso": "simpson",
    },
    "simpson": {
        "clase": "integral-simpson",
        "firma": "simpson(f, a, b, n=100)",
        "cuándo_aplica": "Integrar numéricamente f(x) de a a b usando Simpson (1/3 simple y compuesto, requiere n par).",
        "condiciones": "f integrable. n par (n % 2 == 0) para Simpson compuesto.",
        "modos_fallo": "Si n es impar el método no se puede aplicar directamente; n pequeño da error grande.",
        "uso": "trapecio",
    },
    "diferencias-finitas": {
        "clase": "diferencias-finitas",
        "firma": "diferencias_finitas(f, x, orden=1)",
        "cuándo_aplica": "Aproximar derivadas de f en x usando diferencias finitas (hacia delante, hacia atrás, central).",
        "condiciones": "Paso h > 0 pequeño. Expresar f numéricamente.",
        "modos_fallo": "Si h es muy pequeño se acumula error de redondeo; si es muy grande el error de truncamiento crece.",
        "uso": "trapecio, simpson",
    },
    # --- Optimización ---
    "gradiente-descendente": {
        "clase": "optimizacion-gradiente",
        "firma": "gradiente_descendente(f, df, x0, lr=0.01, tol=1e-6, max_iter=1000)",
        "cuándo_aplica": "Minimizar una función f con gradiente df. Requiere derivada.",
        "condiciones": "f diferenciable. tasa de aprendizaje lr > 0. Si lr demasiado grande diverge.",
        "modos_fallo": "lr > valor óptimo -> divergencia; lr << óptimo -> pocas iteraciones. Puede quedar atrapado en mínimos locales.",
        "uso": "algoritmos-geneticos",
    },
    "algoritmos-geneticos": {
        "clase": "optimizacion-geneticos",
        "firma": "algoritmos_geneticos(objetivo, dominio, poblacion=50, generaciones=100, cruza=0.8, mutacion=0.1)",
        "cuándo_aplica": "Optimizar funciones no diferenciables o con múltiples mínimos locales, usando algoritmos genéticos.",
        "condiciones": "Función objetivo, dominio de búsqueda, parámetros para población, generaciones y tasas de cruza/mutación.",
        "modos_fallo": "Población pequeña o pocas generaciones puede perder la solución óptica. No garantiza óptimo global.",
        "uso": "gradiente-descendente",
    },
}
