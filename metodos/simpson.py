"""Método de métodos numéricos: Simpson."""
def simpson(f, a, b, n=100):
    if isinstance(n, bool) or not isinstance(n, int) or n <= 0 or n % 2:
        raise ValueError("Simpson requiere un número par y positivo de subintervalos.")
    h = (b - a) / n
    total = f(a) + f(b)
    for i in range(1, n, 2):
        total += 4 * f(a + i*h)
    for i in range(2, n-1, 2):
        total += 2 * f(a + i*h)
    return total * h / 3
