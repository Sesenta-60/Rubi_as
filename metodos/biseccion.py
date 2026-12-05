"""Método de métodos numéricos: Biseccion."""
import math

def biseccion(f, a, b, tol=1e-6, max_iter=100):
    if f(a) * f(b) >= 0:
        return None, "No hay cambio de signo en [a,b]. Verifica los límites."
    pasos = []
    c = (a + b) / 2
    for i in range(max_iter):
        fc = f(c)
        pasos.append({"iter": i+1, "a": a, "b": b, "c": c, "f(c)": fc, "tolerancia": tol})
        if abs(fc) < tol or (b - a) / 2 < tol:
            break
        if f(a) * fc < 0:
            b = c
        else:
            a = c
        c = (a + b) / 2
    return {"solucion": c, "iteraciones": i+1, "pasos": pasos}, None
