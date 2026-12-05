"""Método de métodos numéricos: Newton Raphson."""
import math

def newton_raphson(f, df, x0, tol=1e-6, max_iter=100):
    x = x0
    pasos = []
    for i in range(max_iter):
        fx = f(x)
        dfx = df(x)
        if abs(dfx) < 1e-12:
            return {"solucion": None, "iteracion": i+1, "error": "f'(x) ~ 0: derivada casi nula"}
        x_next = x - fx / dfx
        pasos.append({"iter": i+1, "x": x, "f(x)": fx, "df(x)": dfx, "x_next": x_next})
        if abs(x_next - x) < tol:
            return {"solucion": x_next, "iteraciones": i+1, "pasos": pasos}, None
        x = x_next
    return {"solucion": x, "iteraciones": max_iter, "pasos": pasos}, "No convergió en max_iter iteraciones"
