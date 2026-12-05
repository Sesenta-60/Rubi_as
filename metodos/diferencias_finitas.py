"""Método de métodos numéricos: Diferencias Finitas."""
import math

def diferencias_finitas(f, x, h=0.01, orden=1):
    if orden == 1:
        return (f(x + h) - f(x)) / h  # hacia delante
    elif orden == 2:
        return (f(x + h) - 2*f(x) + f(x - h)) / h**2
    else:
        return (f(x + 2*h) - 2*f(x) + f(x - 2*h)) / (4*h**2)
