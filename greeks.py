import math
from scipy.stats import norm


def bs_delta_put(S: float, K: float, T: float, r: float, sigma: float) -> float:
    """Black-Scholes Delta for a European PUT.

    S: spot, K: strike, T: years to expiry, r: risk-free rate, sigma: implied vol.
    Returns a negative number in (-1, 0).
    """
    if T <= 0 or sigma <= 0 or S <= 0 or K <= 0:
        return 0.0
    d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / (sigma * math.sqrt(T))
    return norm.cdf(d1) - 1.0


def bs_delta_call(S: float, K: float, T: float, r: float, sigma: float) -> float:
    if T <= 0 or sigma <= 0 or S <= 0 or K <= 0:
        return 0.0
    d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / (sigma * math.sqrt(T))
    return norm.cdf(d1)


def prob_assignment_from_delta(delta: float) -> float:
    """Approximate assignment probability ≈ |Delta|. Industry-standard heuristic."""
    return abs(delta)
