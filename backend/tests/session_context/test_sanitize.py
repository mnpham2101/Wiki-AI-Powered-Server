from __future__ import annotations

from app.session_context.sanitize import contains_code_or_image, strip_images_and_code


def test_strips_fenced_code_block():
    text = "Before\n```python\nprint('x')\n```\nAfter"
    cleaned = strip_images_and_code(text)
    assert "print" not in cleaned
    assert "Before" in cleaned and "After" in cleaned


def test_strips_inline_code_span():
    cleaned = strip_images_and_code("Use `foo()` to call it")
    assert "foo()" not in cleaned
    assert "Use" in cleaned and "to call it" in cleaned


def test_strips_markdown_image():
    cleaned = strip_images_and_code("See the diagram ![diagram](assets/x.svg) below")
    assert "![" not in cleaned and "x.svg" not in cleaned
    assert "See the diagram" in cleaned and "below" in cleaned


def test_strips_html_image():
    cleaned = strip_images_and_code('Look <img src="x.png" alt="x"/> here')
    assert "<img" not in cleaned
    assert "Look" in cleaned and "here" in cleaned


def test_plain_text_is_untouched_apart_from_trimming():
    assert strip_images_and_code("  Plain sentence, no markup.  ") == "Plain sentence, no markup."


def test_empty_and_none_input_return_empty_string():
    assert strip_images_and_code("") == ""
    assert strip_images_and_code(None) == ""


def test_contains_code_or_image_true_cases():
    assert contains_code_or_image("```x = 1```")
    assert contains_code_or_image("`inline`")
    assert contains_code_or_image("![alt](img.png)")
    assert contains_code_or_image('<img src="a.png">')


def test_contains_code_or_image_false_for_plain_text():
    assert not contains_code_or_image("Just a plain requirement description.")
