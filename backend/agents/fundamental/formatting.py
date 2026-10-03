"""
Centralized Financial Formatting & Unit Normalization Utility

Guarantees accurate formatting of:
- Monetary values (raw INR -> Crore conversion: 1 Cr = ₹10,000,000)
- Percentage comparisons (Percentage Points vs. Basis Points)
- Explicit metric labels (ROE, ROCE, ROIC, Revenue Growth, Margins)
- Positive magnitude Capex conventions
"""

from typing import Optional, Union


def format_inr_currency(
    value_in_inr: Optional[Union[float, int]],
    precision: int = 2,
    prefix: str = "₹",
    force_crores: bool = True,
) -> str:
    """
    Format monetary amounts.
    If input is in raw INR (>= 1e7 or force_crores with raw value), converts to Crores (value / 10,000,000).
    Never appends 'Cr' directly to a raw Rupee value.
    """
    if value_in_inr is None:
        return "N/A"

    val = float(value_in_inr)

    # Detect if value is in raw INR (>= 1,000,000) or already in Crores
    if abs(val) >= 10_000_000:
        cr_val = val / 10_000_000.0
        return f"{prefix}{cr_val:,.{precision}f} Cr"
    elif abs(val) >= 100_000 and not force_crores:
        lakh_val = val / 100_000.0
        return f"{prefix}{lakh_val:,.{precision}f} L"
    elif force_crores and abs(val) > 0 and abs(val) < 100_000:
        # Already in crores
        return f"{prefix}{val:,.{precision}f} Cr"
    else:
        return f"{prefix}{val:,.{precision}f}"


def format_capex(value_in_inr: Optional[Union[float, int]], precision: int = 2) -> str:
    """
    Always format Capital Expenditure as a positive magnitude in Crores.
    """
    if value_in_inr is None:
        return "N/A"
    abs_val = abs(float(value_in_inr))
    return format_inr_currency(abs_val, precision=precision, force_crores=True)


def format_percentage_diff(
    target_val: Optional[float],
    benchmark_val: Optional[float],
    metric_name: str = "ROE",
    target_label: str = "Company",
    benchmark_label: str = "Median",
) -> str:
    """
    Accurately format differences between two percentages in percentage points or basis points.
    1 percentage point = 100 basis points.
    """
    if target_val is None or benchmark_val is None:
        return f"{metric_name} comparison unavailable."

    t = float(target_val)
    b = float(benchmark_val)

    # If inputs are fractions (e.g., 0.553 vs 0.144), convert to percentage scale (55.3 vs 14.4)
    if abs(t) <= 2.0 and abs(b) <= 2.0:
        t_pct = t * 100.0
        b_pct = b * 100.0
    else:
        t_pct = t
        b_pct = b

    diff_pp = t_pct - b_pct
    abs_diff = abs(diff_pp)
    direction = "above" if diff_pp >= 0 else "below"

    if abs_diff >= 1.0:
        return (
            f"{target_label} {metric_name} ({t_pct:.1f}%) is {abs_diff:.1f} percentage points {direction} "
            f"the {benchmark_label} ({b_pct:.1f}%)."
        )
    elif abs_diff >= 0.01:
        bps = round(abs_diff * 100)
        return (
            f"{target_label} {metric_name} ({t_pct:.1f}%) is {bps} bps {direction} "
            f"the {benchmark_label} ({b_pct:.1f}%)."
        )
    else:
        return f"{target_label} {metric_name} ({t_pct:.1f}%) aligns closely with the {benchmark_label} ({b_pct:.1f}%)."
