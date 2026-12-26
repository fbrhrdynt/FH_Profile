def rupiah(amount: int) -> str:
    sign = "-" if amount < 0 else ""
    return f"{sign}Rp{abs(amount):,}".replace(",", ".")


def short_rupiah(amount: int) -> str:
    """For chart axes: 1500000 becomes 1,5 jt."""
    for size, unit in ((1_000_000_000, "M"), (1_000_000, "jt"), (1_000, "rb")):
        if amount >= size:
            return f"{amount / size:.2f}".rstrip("0").rstrip(".").replace(".", ",") + f" {unit}"
    return str(amount)


def percent_of(amount: int, percent: int) -> int:
    """Rounded down to a whole rupiah."""
    return amount * percent // 100
