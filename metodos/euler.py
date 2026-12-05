"""Método de métodos numéricos: Euler."""
import math

def euler(f, t0, y0, t_final, h, n_pasos=100):
    pasos = []
    t, y = t0, y0
    for i in range(n_pasos):
        k1 = f(t, y)
        y_next = y + h * k1
        pasos.append({"t": round(t, 6), "y": round(y, 6), "k1": round(k1, 6), "y_next": round(y_next, 6)})
        t, y = t + h, y_next
    return pasos, y

def RK4(f, t0, y0, t_final, h, n_pasos=100):
    pasos = []
    t, y = t0, y0
    for i in range(n_pasos):
        k1 = f(t, y)
        k2 = f(t + h/2, y + h*k1/2)
        k3 = f(t + h/2, y + h*k2/2)
        k4 = f(t + h, y + h*k3)
        y_next = y + h/6 * (k1 + 2*k2 + 2*k3 + k4)
        pasos.append({"t": round(t, 6), "y": round(y, 6), "k1": round(k1, 6), "k2": round(k2, 6),
                      "k3": round(k3, 6), "k4": round(k4, 6), "y_next": round(y_next, 6)})
        t, y = t + h, y_next
    return pasos, y
