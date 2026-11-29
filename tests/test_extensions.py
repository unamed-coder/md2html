"""Obsidian Callout / Mermaid / KaTeX 三个扩展的专项测试。

重点覆盖两件事：
1. 开关真的有效——关掉后必须退回普通 HTML，而不是照样输出扩展结构
2. 服务端不做渲染——只输出带 class 的标记，排版交给前端
"""

from __future__ import annotations

import pytest

from md2html.assets import (
    KATEX_AUTO_RENDER,
    KATEX_CSS,
    MERMAID_ESM,
    build_head,
    build_tail,
)
from md2html.core import EXTENSIONS, RenderOptions, convert

CALLOUT = "> [!warning] 小心\n> 正文内容\n"
MERMAID = "```mermaid\ngraph TD\n  A-->B\n```\n"
MATH = "行内 $a_b$ 公式。\n"
MATH_BLOCK = "$$\nE = mc^2\n$$\n"


# ---------- Callout ----------


def test_callout_renders_structure():
    html = convert(CALLOUT)
    assert 'class="md2html-callout"' in html
    assert 'data-callout="warning"' in html
    assert "小心" in html
    assert "正文内容" in html


def test_callout_body_is_really_parsed():
    """正文里的 markdown 必须是真解析，不是原样文本。"""
    html = convert("> [!note] t\n> **粗** 和 `code`\n")
    assert "<strong>粗</strong>" in html
    assert "<code>code</code>" in html


def test_callout_unknown_type_falls_back():
    html = convert("> [!custom-type] x\n> y\n")
    assert 'data-callout="custom-type"' in html


def test_callout_disabled_falls_back_to_blockquote():
    html = convert(CALLOUT, RenderOptions(callouts=False))
    assert "md2html-callout" not in html
    assert "<blockquote>" in html


def test_callout_fold_uses_details():
    html = convert("> [!faq]- 折叠\n> 内容\n")
    assert "<details" in html
    assert "<summary>" in html


# ---------- Mermaid ----------


def test_mermaid_becomes_pre_tag():
    html = convert(MERMAID)
    assert '<pre class="mermaid"' in html
    assert "graph TD" in html


def test_mermaid_escapes_arrow():
    """-->` 必须转义，否则破坏 HTML 结构。"""
    html = convert(MERMAID)
    assert "A--&gt;B" in html
    assert "A-->B" not in html


def test_mermaid_disabled_is_plain_code_block():
    html = convert(MERMAID, RenderOptions(mermaid=False))
    assert 'class="mermaid"' not in html
    assert "language-mermaid" in html


def test_other_languages_untouched():
    html = convert("```python\nx = 1\n```\n")
    assert "language-python" in html
    assert 'class="mermaid"' not in html


# ---------- KaTeX（方案 A：服务端保留原始 TeX）----------


def test_inline_math_keeps_raw_tex():
    """核心目标：$a_b$ 的下划线不能被 markdown 变成 <em>。"""
    html = convert(MATH)
    assert '<span class="math">a_b</span>' in html
    assert "<em>" not in html


def test_inline_math_curly_braces_survive():
    html = convert("$x_{i+1}$\n")
    assert '<span class="math">x_{i+1}</span>' in html


def test_block_math():
    html = convert(MATH_BLOCK)
    assert '<div class="math">E = mc^2</div>' in html


def test_dollar_amount_not_treated_as_math():
    """金额不能误判成公式。"""
    html = convert("价格是 $5 起。\n")
    assert 'class="math"' not in html
    assert "$5" in html


def test_math_disabled_leaves_dollar_alone():
    html = convert(MATH, RenderOptions(math=False))
    assert 'class="math"' not in html


def test_math_escapes_html_in_tex():
    html = convert("$a < b$\n")
    assert "&lt;" in html


# ---------- 组合开关 ----------


def test_no_gfm_plus_math_still_works():
    """关掉 GFM 后行内规则顺序会变，公式仍须可用。"""
    html = convert(MATH, RenderOptions(gfm=False))
    assert '<span class="math">a_b</span>' in html


def test_escape_html_plus_math():
    html = convert(MATH, RenderOptions(escape=True))
    assert 'class="math"' in html


def test_all_extensions_off_is_plain_html():
    html = convert(
        CALLOUT + "\n" + MERMAID + "\n" + MATH,
        RenderOptions(callouts=False, mermaid=False, math=False, assets=False),
    )
    assert "md2html-callout" not in html
    assert 'class="mermaid"' not in html
    assert 'class="math"' not in html


def test_extensions_are_registered():
    assert set(EXTENSIONS) == {"callouts", "mermaid", "math"}


# ---------- 前端资源注入 ----------


def test_fragment_injects_assets_by_default():
    """用户确认的默认：片段也注入，产物双击可渲染。"""
    html = convert("# hi")
    assert KATEX_CSS in html
    assert MERMAID_ESM in html
    assert "<h1>hi</h1>" in html


def test_no_assets_drops_everything():
    html = convert("# hi", RenderOptions(assets=False))
    assert "cdn.jsdelivr.net" not in html
    assert "<script" not in html


def test_full_document_has_assets_in_head():
    html = convert("# hi", RenderOptions(full_document=True))
    head = html.split("</head>")[0]
    assert KATEX_CSS in head
    assert KATEX_AUTO_RENDER in head
    assert html.rstrip().endswith("</html>")
    # 引导脚本应在 body 末尾
    assert html.index("<body>") < html.index("mermaid.run")


def test_mermaid_only_injection():
    head, tail = build_head(math=False, mermaid=True), build_tail(math=False, mermaid=True)
    assert MERMAID_ESM in tail
    assert KATEX_CSS not in head


def test_math_only_injection():
    head, tail = build_head(math=True, mermaid=False), build_tail(math=True, mermaid=False)
    assert KATEX_CSS in head
    assert MERMAID_ESM not in tail


def test_all_off_injects_nothing():
    assert build_head(math=False, mermaid=False) == ""
    assert build_tail(math=False, mermaid=False) == ""


def test_folded_callout_uses_details():
    html = convert("> [!faq]- 折叠\n> 内容\n")
    assert "<details" in html and "<summary>" in html and " open" not in html.split(">")[0]


def test_lazy_continuation_does_not_swallow_next_callout():
    """标题行后紧跟无 '>' 的续行时，不能吞掉后面的块。"""
    html = convert("> [!note] 懒续行\n不是引用。\n\n> [!tip] 第二个\n> 正文\n")
    assert html.count('class="md2html-callout"') == 2
    assert "不是引用。" in html


def test_two_callouts_in_a_row():
    html = convert("> [!note] 一\n> a\n\n> [!tip] 二\n> b\n")
    assert html.count('class="md2html-callout"') == 2
    assert "<p>b</p>" in html
