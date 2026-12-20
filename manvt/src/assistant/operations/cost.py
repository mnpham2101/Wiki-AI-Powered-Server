"""Tính chi phí từ token đo thật (usage_metadata trong response của model).

Giá USD / 1M token, tra từ trang giá chính thức của OpenAI ngày 2026-12-19:
https://developers.openai.com/api/docs/models/gpt-4o-mini
Cập nhật bảng này khi đổi model hoặc khi giá thay đổi.
"""

from __future__ import annotations

PRICES_PER_1M: dict[str, tuple[float, float]] = {
    "gpt-4o-mini": (0.15, 0.60),
}


def model_key(model_name: str) -> str:
    # Cổng AI của khoá học dùng tên "GPT-4o-mini" (chữ hoa): chuẩn hoá về chữ thường để khớp bảng giá.
    return model_name.split(":", 1)[-1].lower()


def cost_usd(model_name: str, input_tokens: int, output_tokens: int) -> float:
    price_in, price_out = PRICES_PER_1M.get(model_key(model_name), (0.0, 0.0))
    return input_tokens / 1_000_000 * price_in + output_tokens / 1_000_000 * price_out
