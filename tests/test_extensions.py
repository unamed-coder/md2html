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
#
# 断言锁定的是「与 Obsidian 导出 HTML 同构」这条契约：class 名、data 属性、
# DOM 层级都对得上 Obsidian 官方导出，这样用户的 Obsidian 主题 CSS 能直接套用。
# 所以下面的选择器一律用 .callout / .callout-title-inner 这类 Obsidian 名字，
# 而不是本工具内部的命名。


def test_callout_renders_structure():
    html = convert(CALLOUT)
    assert 'class="callout"' in html
    assert 'data-callout="warning"' in html
    assert 'data-callout-metadata=""' in html
    assert "小心" in html
    assert "正文内容" in html


def test_callout_matches_obsidian_dom():
    """DOM 层级必须与 Obsidian 导出一致：title > (icon, title-inner)，content 平级。"""
    html = convert(CALLOUT, RenderOptions(assets=False))
    assert 'class="callout-title"' in html
    assert 'class="callout-icon"' in html
    assert 'class="callout-title-inner"' in html
    assert 'class="callout-content"' in html
    # 图标是内联 SVG 而非 emoji，颜色才能跟随 --callout-color
    assert "<svg" in html and "lucide-alert-triangle" in html
    # 颜色与图标以 CSS 变量内联，Obsidian 导出同样如此
    assert "--callout-color:var(--callout-warning)" in html
    assert "--callout-icon:lucide-alert-triangle" in html


def test_callout_body_is_really_parsed():
    """正文里的 markdown 必须是真解析，不是原样文本。"""
    html = convert("> [!note] t\n> **粗** 和 `code`\n")
    assert "<strong>粗</strong>" in html
    assert "<code>code</code>" in html


def test_callout_unknown_type_falls_back():
    """未知类型保留原类型名（便于自定义 CSS），样式回退到 note。"""
    html = convert("> [!custom-type] x\n> y\n")
    assert 'data-callout="custom-type"' in html
    assert "--callout-color:var(--callout-default)" in html


def test_callout_type_alias_shares_palette():
    """Obsidian 的别名类型（tip/hint、faq/help）共用同一套色板与图标。"""
    assert "--callout-tip" in convert("> [!hint] x\n> y\n")
    assert "--callout-tip" in convert("> [!tip] x\n> y\n")
    assert "--callout-question" in convert("> [!faq] x\n> y\n")
    assert "--callout-question" in convert("> [!help] x\n> y\n")


def test_callout_disabled_falls_back_to_blockquote():
    html = convert(CALLOUT, RenderOptions(callouts=False))
    assert 'class="callout"' not in html
    assert "<blockquote>" in html


def test_callout_fold_uses_details():
    html = convert("> [!faq]- 折叠\n> 内容\n")
    assert "<details" in html
    assert "<summary>" in html
    assert 'is-collapsible' in html
    assert 'class="callout-fold"' in html


def test_callout_fold_default_state():
    """'-' 折叠（无 open）、'+' 展开（有 open）、无符号不可折叠。"""
    folded = convert("> [!faq]- a\n> b\n", RenderOptions(assets=False))
    unfolded = convert("> [!faq]+ a\n> b\n", RenderOptions(assets=False))
    plain = convert("> [!faq] a\n> b\n", RenderOptions(assets=False))
    assert 'data-callout-fold="-"' in folded and "<details" in folded
    assert "<details" in unfolded and " open>" in unfolded
    assert 'data-callout-fold="+"' in unfolded
    assert 'data-callout-fold=""' in plain
    assert "<details" not in plain


def test_callout_non_fold_has_no_placeholder_paragraph():
    """普通 callout 不该有多余的空 <p> 占位（只有折叠形态才需要）。"""
    html = convert(CALLOUT, RenderOptions(assets=False))
    content = html.split('class="callout-content">')[1]
    assert content.startswith("<p>正文内容")


def test_callout_escapes_title():
    """标题来自用户输入，必须转义，不能击穿结构。"""
    html = convert('> [!note] <b>标题</b> "x"\n> 正文\n', RenderOptions(assets=False))
    assert "&lt;b&gt;标题&lt;/b&gt;" in html
    assert "<b>标题</b>" not in html
    assert "正文" in html


def test_malformed_type_degrades_to_blockquote():
    """类型名含非法字符（引号、尖括号）时不匹配 callout，安全退化成普通引用。"""
    html = convert('> [!x"<script>] 标题\n> 正文\n', RenderOptions(assets=False))
    assert 'class="callout"' not in html
    assert "<blockquote>" in html


def test_plain_quote_unaffected_by_callout_rule():
    """同样 escape 设置下，启用 callouts 不改变普通引用的解析结果。

    对照必须是同一 escape 设置的裸 mistune：默认 escape=False 本来就原样透出
    HTML，不能拿 mistune 默认的 escape=True 当基线，否则会误判成 callout 击穿转义。
    """
    import mistune

    from md2html.core import create_converter
    src = "> 普通 <b>引用</b>\n> [!note] 看着像但不是\n> **粗**\n"
    with_callout = create_converter(RenderOptions(assets=False))(src)
    without = mistune.create_markdown(
        escape=False, plugins=list(RenderOptions().plugins)
    )(src)
    assert with_callout == without
    assert "callout" not in with_callout


def test_callout_css_injected_by_default():
    """Callout 无需 JS（折叠靠原生 <details>），但必须有内联 CSS，否则裸 div。"""
    html = convert("# hi")
    assert "<style>" in html
    assert ".callout" in html
    assert "--callout-warning" in html
    assert ".md2html .callout" in html  # 作用域收在 .md2html 下，不污染宿主页面


def test_callout_css_not_injected_when_disabled():
    head = build_head(math=False, mermaid=False, callouts=False)
    assert head == ""


def test_callout_css_scoped_does_not_leak():
    """每条规则的选择器都收在 .md2html 作用域内，不能污染宿主页面。

    用花括号配对粗解析：抽出「{ 之前的那段选择器文本」，逐个逗号片段检查前缀。
    @media 这类嵌套块本身不算规则，其内部规则仍须带作用域。
    """
    import re as _re

    from md2html.assets import CALLOUT_CSS_PATH

    css = CALLOUT_CSS_PATH.read_text(encoding='utf-8')
    # 去掉注释后按规则切：selector { body }
    css_no_comment = _re.sub(r"/\*.*?\*/", "", css, flags=_re.S)
    for selector_part in _re.findall(r"([^{}]*)\{[^{}]*\}", css_no_comment):
        raw = selector_part.strip()
        if not raw or raw.startswith("@"):
            continue
        for sel in raw.split(","):
            sel = sel.strip()
            if not sel:
                continue
            assert sel.startswith(".md2html"), f"未加作用域的选择器: {sel}"


def test_folded_callout_uses_details():
    html = convert("> [!faq]- 折叠\n> 内容\n")
    assert "<details" in html and "<summary>" in html and " open" not in html.split(">")[0]


def test_lazy_continuation_does_not_swallow_next_callout():
    """标题行后紧跟无 '>' 的续行时，不能吞掉后面的块。"""
    html = convert("> [!note] 懒续行\n不是引用。\n\n> [!tip] 第二个\n> 正文\n", RenderOptions(assets=False))
    assert html.count('class="callout"') == 2
    assert "不是引用。" in html


def test_two_callouts_in_a_row():
    html = convert("> [!note] 一\n> a\n\n> [!tip] 二\n> b\n", RenderOptions(assets=False))
    assert html.count('class="callout"') == 2
    assert "<p>b</p>" in html
