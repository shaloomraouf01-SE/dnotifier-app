"""Offline checks for the Reference Driven UI Agent — no DNotifier keys needed."""
import base64
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_agent import (extract_html, extract_json, load_image, looks_like_html,
                      resolve_html, vision_input)


def test_extract_html_from_fenced_block():
    out = extract_html("Here you go:\n```html\n<h1>Hi</h1>\n```\nDone")
    assert out == "<h1>Hi</h1>", out


def test_extract_json():
    data = extract_json('Some text {"score_out_of_10": 8, "fixes": []} more')
    assert data["score_out_of_10"] == 8


def test_resolve_html_prefers_saved_file(tmp_path):
    # Builder saved the code itself and replied with only a confirmation.
    saved = tmp_path / "dashboard.html"
    saved.write_text("<html><body>Saved</body></html>", encoding="utf-8")
    out = resolve_html("The HTML code has been saved as `dashboard.html`.",
                       str(saved))
    assert "Saved" in out


def test_resolve_html_from_fenced_block():
    assert resolve_html("```html\n<h1>Hi</h1>\n```") == "<h1>Hi</h1>"


def test_resolve_html_confirmation_only_is_not_html():
    out = resolve_html("The HTML code has been saved as `dashboard.html`.")
    assert not looks_like_html(out)


def test_vision_input_shape(tmp_path):
    img = tmp_path / "ref.png"
    # Minimal 1x1 PNG
    img.write_bytes(base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="))
    mime, b64 = load_image(str(img))
    assert mime == "image/png" and b64
    msg = vision_input(mime, b64, "Analyze this")
    parts = msg["messages"][0]["content"]
    assert parts[0]["type"] == "text"
    assert parts[1]["type"] == "image"
    assert parts[1]["mimeType"] == "image/png"
    assert parts[1]["base64"] == b64
