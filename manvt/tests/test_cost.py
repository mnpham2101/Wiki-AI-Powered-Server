from assistant.operations.cost import cost_usd


def test_cost_gpt4o_mini():
    # 1M input * 0.15 + 1M output * 0.60
    assert abs(cost_usd("openai:gpt-4o-mini", 1_000_000, 1_000_000) - 0.75) < 1e-9


def test_cost_model_name_case_insensitive():
    # Cổng AI khoá học trả tên "GPT-4o-mini": vẫn phải tính đúng giá gpt-4o-mini, không ra 0.
    assert abs(cost_usd("openai:GPT-4o-mini", 1_000_000, 1_000_000) - 0.75) < 1e-9


def test_unknown_model_zero():
    assert cost_usd("x:unknown", 1000, 1000) == 0.0
