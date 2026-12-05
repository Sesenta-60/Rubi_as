"""Método de métodos numéricos: Algoritmos Geneticos."""
import math

def algoritmos_geneticos(objetivo, dominio, poblacion=50, generaciones=100, cruza=0.8, mutacion=0.1):
    import random
    minima, maxima = dominio
    poblacion_actual = [random.uniform(minima, maxima) for _ in range(poblacion)]
    mejor_x, mejor_f = None, float('inf')
    for gen in range(generaciones):
        # Evaluar
        puntuados = sorted([(objetivo(x), x) for x in poblacion_actual])
        mejor_x, mejor_f = puntuados[0]
        # Selección
        padres = puntuados[:poblacion//2]
        # Cruza
        nuevos = []
        for i in range(poblacion // 2):
            p1, p2 = padres[i*2], padres[i*2+1]
            if random.random() < cruza:
                cp = random.uniform(minima, maxima)
                nuevo1 = p1[1] + cp * (p2[1] - p1[1])
                nuevo2 = p2[1] + cp * (p1[1] - p2[1])
                nuevos.append(max(minima, min(maxima, nuevo1)))
                nuevos.append(max(minima, min(maxima, nuevo2)))
            else:
                nuevos.append(p1[1])
                nuevos.append(p2[1])
        # Mutación
        poblacion_actual = [max(minima, min(maxima, x + random.gauss(0, mutacion))) for x in nuevos]
    return {"solucion": mejor_x, "valor": mejor_f, "generaciones": generaciones, "poblacion": poblacion}
