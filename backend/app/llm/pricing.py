"""Versioned approximate USD pricing per 1M tokens for cost observability."""

MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    # model_name: (input_usd_per_1m, output_usd_per_1m)
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1": (2.00, 8.00),
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.5-pro": (1.25, 10.00),
    "claude-sonnet-4-5": (3.00, 15.00),
    "claude-3-7-sonnet": (3.00, 15.00),
}

AVAILABLE_PROVIDER_MODELS: dict[str, list[str]] = {
    "gemini": ["gemini-2.5-flash", "gemini-2.5-pro"],
    "openai": ["gpt-4.1-mini", "gpt-4.1"],
    "anthropic": ["claude-sonnet-4-5", "claude-3-7-sonnet"],
}


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    in_price, out_price = MODEL_PRICING_PER_1M.get(model, (1.00, 3.00))
    cost = (max(0, input_tokens) / 1_000_000.0) * in_price + (max(0, output_tokens) / 1_000_000.0) * out_price
    return round(cost, 6)
