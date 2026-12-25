def rupiah(amount: int) -> str:
    sign = "-" if amount < 0 else ""
    return f"{sign}Rp{abs(amount):,}".replace(",", ".")


def percent_of(amount: int, percent: int) -> int:
    """Rounded down to a whole rupiah."""
    return amount * percent // 100
