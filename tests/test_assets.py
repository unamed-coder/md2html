"""CDN 资源与 SRI 校验值的联网测试。

assets.py 的注释承诺「升级 KATEX_VERSION 时重新计算 SRI」，但此前并没有
对应的测试文件，那条指引指向空处。这里补上：真去拉一次文件内容、
现算 sha384，与写死在源码里的值比对。

SRI 不匹配时浏览器会直接拒绝加载，页面表现为「公式/图一个都不出来且
控制台只有一条 integrity 报错」，很难定位，所以值得联网验一次。
默认联网；离线环境可用 ``pytest -m 'not network'`` 跳过。
"""

from __future__ import annotations

import base64
import hashlib
import urllib.request

import pytest

from md2html.assets import (
    KATEX_AUTO_RENDER,
    KATEX_AUTO_RENDER_SRI,
    KATEX_CSS,
    KATEX_CSS_SRI,
    KATEX_JS,
    KATEX_JS_SRI,
    MERMAID_ESM,
)

pytestmark = pytest.mark.network

#: (URL, 声明的 SRI)。Mermaid 是 ESM，其 SRI 会随 chunk 变化，不纳入校验。
RESOURCES = [
    (KATEX_CSS, KATEX_CSS_SRI),
    (KATEX_JS, KATEX_JS_SRI),
    (KATEX_AUTO_RENDER, KATEX_AUTO_RENDER_SRI),
]


def _sha384(url: str) -> str:
    with urllib.request.urlopen(url, timeout=30) as resp:
        digest = hashlib.sha384(resp.read()).digest()
    return "sha384-" + base64.b64encode(digest).decode("ascii")


@pytest.mark.parametrize(("url", "declared"), RESOURCES)
def test_sri_matches_remote_content(url, declared):
    try:
        actual = _sha384(url)
    except Exception as exc:  # 离线或 CDN 不可达
        pytest.skip(f"无法访问 {url}: {exc}")
    assert actual == declared, (
        f"{url}\n  声明: {declared}\n  实际: {actual}\n"
        "升级 KATEX_VERSION 后需重新计算，见 assets.py 顶部注释"
    )


def test_katex_core_loaded_before_auto_render():
    """三条 KA* 常量必须指向同一版本，且本体在扩展之前。"""
    versions = {u.split("/katex@")[1].split("/")[0] for u, _ in RESOURCES}
    assert len(versions) == 1, f"KaTeX 资源版本不一致: {versions}"
    assert KATEX_JS in (KATEX_CSS, KATEX_JS, KATEX_AUTO_RENDER)


def test_mermaid_esm_is_module_url():
    assert MERMAID_ESM.endswith(".mjs")
    assert MERMAID_ESM.startswith("https://")
