"""
pricing.py - Indian Rupee (INR) Formatting and Rental Tax Calculations
"""

GST_RATE = 0.18
SERVICE_FEE_INR = 199.00


def format_inr(amount, show_decimals=None):
    """
    Format a numeric amount in Indian Rupee grouping (e.g., ₹1,25,000).

    If show_decimals is None, '.00' is omitted for whole rupee amounts.
    """
    try:
        value = float(amount or 0)
    except (TypeError, ValueError):
        value = 0.0

    negative = value < 0
    value = abs(value)

    if show_decimals is True:
        formatted_num = f"{value:.2f}"
    elif show_decimals is False:
        formatted_num = f"{round(value)}"
    else:
        rounded = round(value, 2)
        if rounded.is_integer():
            formatted_num = f"{int(rounded)}"
        else:
            formatted_num = f"{rounded:.2f}"

    if "." in formatted_num:
        int_part, dec_part = formatted_num.split(".")
        dec_suffix = "." + dec_part
    else:
        int_part = formatted_num
        dec_suffix = ""

    if len(int_part) > 3:
        last_three = int_part[-3:]
        remaining = int_part[:-3]
        groups = []
        while len(remaining) > 2:
            groups.append(remaining[-2:])
            remaining = remaining[:-2]
        if remaining:
            groups.append(remaining)
        grouped_int = ",".join(reversed(groups)) + "," + last_three
    else:
        grouped_int = int_part

    sign = "-" if negative else ""
    return f"{sign}₹{grouped_int}{dec_suffix}"


def calculate_rental_breakdown(daily_rate, total_days):
    """Return base rental, 18% GST, service fee, and final payable amount in INR."""
    days = max(int(total_days), 1)
    rate = float(daily_rate)
    base_amount = round(rate * days, 2)
    gst_amount = round(base_amount * GST_RATE, 2)
    service_fee = round(SERVICE_FEE_INR, 2)
    total_price = round(base_amount + gst_amount + service_fee, 2)
    return {
        "total_days": days,
        "daily_rate": rate,
        "base_amount": base_amount,
        "gst_amount": gst_amount,
        "service_fee": service_fee,
        "total_price": total_price,
    }
