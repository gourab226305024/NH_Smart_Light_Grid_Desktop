
# Utility functions for the PoC

GRID_EMISSION_FACTOR_KG_PER_KWH = 0.82  # India approx
KG_PER_CARBON_CREDIT = 1000.0  # 1 credit ≈ 1 ton CO2


def kwh_to_co2_kg(kwh: float) -> float:
    return max(0.0, kwh) * GRID_EMISSION_FACTOR_KG_PER_KWH


def co2_kg_to_carbon_credits(co2_kg: float) -> float:
    return max(0.0, co2_kg) / KG_PER_CARBON_CREDIT


def format_dt(dt) -> str:
    try:
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return str(dt)


def money_inr(x: float) -> str:
    # Simple INR formatting
    return f"₹{x:,.0f}"
