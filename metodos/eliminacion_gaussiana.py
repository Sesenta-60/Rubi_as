"""Método de métodos numéricos: Eliminacion Gaussiana."""
import math

def eliminacion_gaussiana(A, b):
    n = len(A)
    A = [row[:] for row in A]
    b = b[:]
    for i in range(n):
        # Pivoteo parcial
        pivote = max(range(i, n), key=lambda j: abs(A[j][i]))
        if abs(A[pivote][i]) < 1e-12:
            return {"solucion": None, "error": "Matriz singular o casi singular"}
        if pivote != i:
            A[i], A[pivote] = A[pivote], A[i]
            b[i], b[pivote] = b[pivote], b[i]
        for j in range(i+1, n):
            factor = A[j][i] / A[i][i]
            for k in range(i, n):
                A[j][k] -= factor * A[i][k]
            b[j] -= factor * b[i]
    # Sustitución hacia atrás
    x = [0] * n
    for i in range(n-1, -1, -1):
        x[i] = (b[i] - sum(A[i][j] * x[j] for j in range(i+1, n))) / A[i][i]
    return {"solucion": x, "pasos": "Eliminación gaussiana con pivoteo"}, None
