"""Método de métodos numéricos: Minimos Cuadrados."""
import math

def minimos_cuadrados(x, y, grado=1):
    import numpy as np
    A = np.vstack([x**i for i in range(grado+1)]).T
    coeffs = np.linalg.lstsq(A, y, rcond=None)[0]
    return {"coeficientes": coeffs.tolist()}
