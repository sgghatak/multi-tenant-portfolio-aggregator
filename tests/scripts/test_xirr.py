import math
from datetime import date, datetime
from typing import List, Tuple, Optional

def calculate_xirr(cashflows: List[Tuple[date, float]], guess: float = 0.12, max_iter: int = 100, tol: float = 1e-6) -> Optional[float]:
    """
    Pure Python Newton-Raphson XIRR solver with Bisection fallback.
    cashflows: List of (date, amount) tuples.
    Returns annualized internal rate of return as percentage (e.g. 18.5 for 18.5%) or None.
    """
    if len(cashflows) < 2:
        return None

    clean_cf = [(d, a) for d, a in cashflows if abs(a) > 1e-4]
    if len(clean_cf) < 2:
        return None

    has_pos = any(a > 0 for _, a in clean_cf)
    has_neg = any(a < 0 for _, a in clean_cf)
    if not (has_pos and has_neg):
        return None

    clean_cf.sort(key=lambda x: x[0])
    d0 = clean_cf[0][0]
    events = [((d - d0).days / 365.0, a) for d, a in clean_cf]

    def npv(r: float) -> float:
        if r <= -0.99999:
            return float('inf')
        total = 0.0
        for t, a in events:
            try:
                total += a * ((1.0 + r) ** (-t))
            except (OverflowError, ZeroDivisionError, ValueError):
                return float('inf')
        return total

    def dnpv(r: float) -> float:
        if r <= -0.99999:
            return float('inf')
        total = 0.0
        for t, a in events:
            try:
                total += -t * a * ((1.0 + r) ** (-t - 1.0))
            except (OverflowError, ZeroDivisionError, ValueError):
                return float('inf')
        return total

    # 1. Newton-Raphson
    r = guess
    for _ in range(max_iter):
        f = npv(r)
        if abs(f) < tol:
            return round(r * 100.0, 2)
        df = dnpv(r)
        if abs(df) < 1e-12:
            break
        step = f / df
        r_new = r - step
        if r_new <= -0.99 or r_new > 50.0:
            break
        if abs(r_new - r) < tol:
            return round(r_new * 100.0, 2)
        r = r_new

    # 2. Bisection fallback
    low, high = -0.99, 10.0
    f_low = npv(low)
    f_high = npv(high)
    if f_low * f_high > 0:
        return None

    for _ in range(100):
        mid = (low + high) / 2.0
        f_mid = npv(mid)
        if abs(f_mid) < tol or (high - low) < tol:
            return round(mid * 100.0, 2)
        if f_low * f_mid < 0:
            high = mid
            f_high = f_mid
        else:
            low = mid
            f_low = f_mid

    return round(mid * 100.0, 2)

if __name__ == '__main__':
    test_cfs = [(date(2020, 1, 1), -1000.0), (date(2022, 1, 1), 1500.0)]
    print('Test XIRR:', calculate_xirr(test_cfs), '% (Expected ~22.47%)')
