"""Método de métodos numéricos: Factorizacion Lu."""
import math

def factorizacion_lu(A):
    n = len(A)
    L = [[0.0]*n for _ in range(n)]
    U = [row[:] for row in A]
    for i in range(n):
        L[i][i] = 1.0
        for j in range(i, n):
            U[i][j] = U[i][j] - sum(L[i][k] * U[k][j] for k in range(i))
        for j in range(i+1, n):
            L[j][i] = (U[j][i] - sum(L[j][k] * U[k][i] for k in range(i))) / U[i][i]
    return {"L": L, "U": U, "pasos": "Factorización LU"}, None
