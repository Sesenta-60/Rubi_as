"""Método de métodos numéricos: Newton Diferencias Divididas."""
import math

def newton_diferencias_divididas(puntos, x):
    n = len(puntos)
    xs = [p[0] for p in puntos]
    ys = [p[1] for p in puntos]
    #tabla de diferencias divididas
    dd = [row[:] for row in ys]
    for i in range(1, n):
        for j in range(n-1, i-1, -1):
            dd[j] = (dd[j] - dd[j-1]) / (xs[j] - xs[j-i])
    # evaluación por Horner
    resultado = dd[n-1]
    for i in range(n-2, -1, -1):
        resultado = resultado * (x - xs[i]) + dd[i]
    return resultado
