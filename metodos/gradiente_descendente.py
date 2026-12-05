"""Método de métodos numéricos: Gradiente Descendente."""
import math

def gradiente_descendente(f, df, x0, lr=0.01, tol=1e-6, max_iter=1000):
    x = x0
    pasos = []
    for i in range(max_iter):
        grad = df(x)
        x_new = x - lr * grad
        pasos.append({"iter": i+1, "x": x, "grad": grad, "x_new": x_new, "f": f(x)})
        if abs(x_new - x) < tol:
            return {"solucion": x_new, "iteraciones": i+1, "pasos": pasos}, None
        x = x_new
    return {"solucion": x, "iteraciones": max_iter, "pasos": pasos}, "No convergió en max_iter iteraciones"
