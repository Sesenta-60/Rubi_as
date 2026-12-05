"""Método de métodos numéricos: Lagrange."""
import math

def lagrange(puntos, x):
    n = len(puntos)
    xs = [p[0] for p in puntos]
    ys = [p[1] for p in puntos]
    resultado = 0
    for i in range(n):
        li = 1
        for j in range(n):
            if i != j:
                li *= (x - xs[j]) / (xs[i] - xs[j])
        resultado += li * ys[i]
    return resultado
