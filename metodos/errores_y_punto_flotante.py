"""Método de métodos numéricos: Errores Y Punto Flotante."""
import math

def error_absoluto(x_exacto, x_aprox):
    return abs(x_exacto - x_aprox)

def error_relativo(x_exacto, x_aprox):
    if x_exacto == 0:
        return abs(x_aprox) if x_aprox != 0 else 0.0
    return abs(x_exacto - x_aprox) / abs(x_exacto)

def redondeo(valor, cifras=2):
    factor = 10 ** cifras
    return math.floor(valor * factor + 0.5) / factor

def truncamiento(valor, cifras=2):
    factor = 10 ** cifras
    return math.floor(valor * factor) / factor

def propagacion(error_in, error_out=None):
    if error_out is None:
        return error_in
    return math.sqrt(error_in**2 + error_out**2)

def ieee754(decimales):
    return float.hex(decimales) if isinstance(decimales, float) else "No es un float"
