"""CDN 资源注入的测试。

历史上这里有一组联网核对 SRI 的测试；SRI 按用户要求去掉后改成现在的
断言：产物里不出现 integrity/crossorigin，且 KaTeX 的加载顺序正确。
"""

from __future__ import annotations

from md2html.assets import (
    KATEX_AUTO_RENDER,
    KATEX_CSS,
    KATEX_JS,
    MERMAID_ESM,
    build_head,
    build_tail,
)


def test_head_has_no_sri_attributes():
    """去掉 SRI 后不应残留 integrity / crossorigin。"""
    head = build_head(math=True, mermaid=False)
    assert "integrity=" not in head
    assert "crossorigin" not in head


def test_katex_assets_present_and_ordered():
    """样式表 → 本体 → auto-render，顺序错了公式不渲染。"""
    head = build_head(math=True, mermaid=False)
    css_at = head.index(KATEX_CSS)
    js_at = head.index(KATEX_JS)
    auto_at = head.index(KATEX_AUTO_RENDER)
    assert css_at < js_at < auto_at


def test_katex_core_loaded_before_auto_render():
    """三条 KA* 常量必须指向同一版本。"""
    versions = {u.split("/katex@")[1].split("/")[0] for u in (KATEX_CSS, KATEX_JS, KATEX_AUTO_RENDER)}
    assert len(versions) == 1, f"KaTeX 资源版本不一致: {versions}"


def test_katex_bootstrap_is_valid_js_shape():
    """定界符必须是单花括号的合法 JS；写成 {{ 会让整段脚本语法错误。"""
    tail = build_tail(math=True, mermaid=False)
    # 定界符数组本身必须是单花括号；JS 的函数体花括号不受此限
    assert '"left": "$$"' in tail
    assert '{{left' not in tail
    assert 'querySelectorAll' in tail


def test_mermaid_esm_is_module_url():
    assert MERMAID_ESM.endswith(".mjs")
    assert MERMAID_ESM.startswith("https://")
    tail = build_tail(math=False, mermaid=True)
    assert 'type="module"' in tail
    assert MERMAID_ESM in tail
