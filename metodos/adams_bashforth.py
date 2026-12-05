"""Método de métodos numéricos: Adams Bashforth."""
import math

def adams_bashforth(f, t0, y0, t_final, h, n_pasos=100):
    # Arranque con Euler
    t, y = t0, y0
    k1 = f(t, y)
    y_next = y + h * k1
    pasos = [{"t": round(t, 6), "y": round(y, 6), "tipo": "euler-arranque", "y_next": round(y_next, 6)}]
    t, y = t + h, y_next
    # Pasos con AB2
    for i in range(n_pasos - 1):
        k1 = f(t, y)
        y_next = y + h * (1.5 * k1 - 0.5 * (f(t - h, y - h * k1)))
        pasos.append({"t": round(t, 6), "y": round(y, 6), "tipo": "ab2", "y_next": round(y_next, 6)})
        t, y = t + h, y_next
    return pasos, y
