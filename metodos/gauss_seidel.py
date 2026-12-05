"""Método de métodos numéricos: Gauss Seidel."""
import math

def gauss_seidel(A, b, x0=None, tol=1e-6, max_iter=100):
    n = len(A)
    x = x0[:] if x0 else [0.0]*n
    pasos = []
    for i in range(max_iter):
        x_new = x[:]
        for j in range(n):
            x_new[j] = (b[j] - sum(A[j][k]*x_new[k] for k in range(j)) - sum(A[j][k]*x[k] for k in range(j+1, n))) / A[j][j]
        pasos.append({"iter": i+1, "x": x_new[:], "residuo": math.sqrt(sum((x_new[j]-x[j])**2 for j in range(n)))})
        if math.sqrt(sum((x_new[j]-x[j])**2 for j in range(n))) < tol:
            return {"solucion": x_new, "iteraciones": i+1, "pasos": pasos}, None
        x = x_new
    return {"solucion": x, "iteraciones": max_iter, "pasos": pasos}, "No convergió"
