"""converter 模块的单元测试。"""

import pytest

from md2html import Md2HtmlError, convert, convert_file
from md2html.exceptions import InputFileError


def test_convert_wraps_full_html():
    out = convert("# 标题", title="T")
    assert "<!DOCTYPE html>" in out
    assert "<title>T</title>" in out
    assert "<h1" in out
    assert "</html>" in out


def test_convert_bold_and_code():
    out = convert("**粗** 和 `code`")
    assert "<strong>粗</strong>" in out
    assert "<code>code</code>" in out


def test_convert_code_highlight():
    out = convert("```python\ndef f():\n    pass\n```")
    # codehilite 会包一层 div.codehilite
    assert "codehilite" in out


def test_convert_table():
    md = "| A | B |\n| --- | --- |\n| 1 | 2 |"
    out = convert(md)
    assert "<table>" in out
    assert "<th>A</th>" in out


def test_convert_escapes_title():
    out = convert("x", title="<script>&")
    assert "<title>&lt;script&gt;&amp;</title>" in out
    assert "<script>" not in out


def test_convert_file_writes_sibling_html(tmp_path):
    src = tmp_path / "note.md"
    src.write_text("# 你好", encoding="utf-8")
    dst = convert_file(src)
    assert dst == tmp_path / "note.html"
    assert dst.exists()
    assert "你好" in dst.read_text(encoding="utf-8")


def test_convert_file_custom_output(tmp_path):
    src = tmp_path / "a.md"
    src.write_text("hi", encoding="utf-8")
    dst = convert_file(src, tmp_path / "out.html")
    assert dst.name == "out.html"


def test_convert_file_missing_raises(tmp_path):
    with pytest.raises(InputFileError):
        convert_file(tmp_path / "nope.md")


def test_convert_file_directory_raises(tmp_path):
    with pytest.raises(Md2HtmlError):
        convert_file(tmp_path)
