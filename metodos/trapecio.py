"""Método de métodos numéricos: Trapecio."""
import math

def trapecio(f, a, b, n=100):
    h = (b - a) / n
    total = 0.5 * (f(a) + f(b))
    for i in range(1, n):
        total += f(a + i*h)
    resultado = total * h
    return resultado
