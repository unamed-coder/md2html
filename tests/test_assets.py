"""CDN 资源注入的测试。

历史上这里有一组联网核对 SRI 的测试；SRI 按用户要求去掉后改成现在的
断言：产物里不出现 integrity/crossorigin，且 KaTeX 的加载顺序正确。
"""

from __future__ import annotations

from md2html.assets import (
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
    """样式表先于本体。顺序反了首屏会闪一下无样式公式。"""
    head = build_head(math=True, mermaid=False)
    assert head.index(KATEX_CSS) < head.index(KATEX_JS)


def test_katex_auto_render_not_loaded():
    """回归：不得引入 auto-render 扩展。

    auto-render 靠扫描文本里的 $...$ 工作，而 math.py 产出的 .math 节点
    文本已剥掉定界符，它必然零命中、公式静默不渲染。曾因此整站公式
    全废且无任何报错。前端改用 katex.render() 逐节点渲染后，
    这个扩展既无用又有误导性，必须从产物里彻底消失。
    """
    head = build_head(math=True, mermaid=False)
    assert "auto-render" not in head


def test_katex_assets_same_version():
    """CSS 与 JS 必须指向同一 KaTeX 版本，混版会出难以定位的排版错位。"""
    versions = {u.split("/katex@")[1].split("/")[0] for u in (KATEX_CSS, KATEX_JS)}
    assert len(versions) == 1, f"KaTeX 资源版本不一致: {versions}"


def test_katex_bootstrap_is_valid_js_shape():
    """引导脚本必须是用 katex.render 逐节点渲染的形态。"""
    tail = build_tail(math=True, mermaid=False)
    assert "querySelectorAll('.math')" in tail
    assert "katex.render(" in tail
    # 回归：定界符方案已废弃，产物里不该再有扫描用的定界符表
    assert '"left"' not in tail
    # f-string 残留 "{{" 会让整段脚本语法错误
    assert "{{" not in tail


def test_mermaid_esm_is_module_url():
    assert MERMAID_ESM.endswith(".mjs")
    assert MERMAID_ESM.startswith("https://")
    tail = build_tail(math=False, mermaid=True)
    assert 'type="module"' in tail
    assert MERMAID_ESM in tail
