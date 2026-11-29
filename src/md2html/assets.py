"""前端资源注入：KaTeX 与 Mermaid 的 CDN 引用。

设计决定：服务端只输出带标记的 HTML（``<span class="math">``、
``<pre class="mermaid">``），排版画图一律交给浏览器加载 CDN 脚本完成。
所以这一层唯一职责是「往页面里加几行 link/script」，不下载也不内嵌库文件。

片段模式默认也注入（用户已确认）：``md2html x.md > out.html`` 双击即能
看到渲染结果。若把片段嵌进已有 KaTeX/Mermaid 的页面，用 --no-assets 关掉，
避免重复加载与 CSP 冲突。
"""

from __future__ import annotations

KATEX_VERSION = "0.16.9"
MERMAID_VERSION = "11"

_CDN = "https://unpkg.com"

KATEX_CSS = f"{_CDN}/katex@{KATEX_VERSION}/dist/katex.min.css"
#: auto-render 只是扩展，它内部要调 katex.render()，本体必须先加载。
#: 漏掉这一行时 auto-render 静默失败，页面上的 $ 原样留着，没有任何报错。
KATEX_JS = f"{_CDN}/katex@{KATEX_VERSION}/dist/katex.min.js"
KATEX_AUTO_RENDER = f"{_CDN}/katex@{KATEX_VERSION}/dist/contrib/auto-render.min.js"

#: SRI 完整性校验值。必须与实际文件内容一致，否则浏览器会拒绝加载——
#: 升级 KATEX_VERSION 时务必重新计算（见 tests/test_assets.py 里的联网校验测试）：
#:   curl -sL <url> | openssl dgst -sha384 -binary | openssl base64 -A
KATEX_CSS_SRI = (
    "sha384-n8MVd4RsNIU0tAv4ct0nTaAbDJwPJzDEaqSD1odI+WdtXRGWt2kTvGFasHpSy3SV"
)
KATEX_JS_SRI = (
    "sha384-XjKyOOlGwcjNTAIQHIpgOno0Hl1YQqzUOEleOLALmuqehneUG+vnGctmUb0ZY0l8"
)
KATEX_AUTO_RENDER_SRI = (
    "sha384-+VBxd3r6XgURycqtZ117nYw44OOcIax56Z4dCRWbxyPt0Koah1uHoK0o4+/RRE05"
)
MERMAID_ESM = f"{_CDN}/mermaid@{MERMAID_VERSION}/dist/mermaid.esm.min.mjs"

#: 分段定界符：与 math.py 产出的 class 对应。display 优先，避免 $$ 被 $ 抢先。
#: 注意这不是 f-string，花括号写单个即可——写成 {{ 会原样进产物，
#: 导致整段 JS 语法错误、公式一个都不渲染。
_MATH_DELIMITERS = (
    '[{"left": "$$", "right": "$$", "display": true}, '
    '{"left": "$", "right": "$", "display": false}]'
)


def katex_head() -> str:
    """KaTeX 的样式表 + 本体 + auto-render 扩展。

    顺序不能变：CSS → katex.min.js → auto-render.min.js。
    """
    return (
        f'<link rel="stylesheet" href="{KATEX_CSS}" '
        f'integrity="{KATEX_CSS_SRI}" crossorigin="anonymous">\n'
        f'<script src="{KATEX_JS}" '
        f'integrity="{KATEX_JS_SRI}" crossorigin="anonymous" defer></script>\n'
        f'<script src="{KATEX_AUTO_RENDER}" '
        f'integrity="{KATEX_AUTO_RENDER_SRI}" crossorigin="anonymous" defer></script>\n'
    )


def katex_bootstrap() -> str:
    """页面末尾执行：把 .math 节点交给 KaTeX 排版。

    不依赖 auto-render 的文本扫描——我们已经有精确的 class 标记，
    直接对节点操作更稳，也不会误伤文档里的普通美元符号。
    """
    return (
        "<script>\n"
        "document.addEventListener('DOMContentLoaded',function(){"
        "if(typeof renderMathInElement!=='function'){"
        "console.warn('[md2html] KaTeX 未加载，公式保持原文（检查 CDN 是否可达）');"
        "return;}"
        "document.querySelectorAll('.math').forEach(function(el){"
        "try{renderMathInElement(el,{delimiters:" + _MATH_DELIMITERS + ","
        "throwOnError:false});}"
        "catch(e){console.warn('[md2html] 公式渲染失败:',e&&e.message);}"
        "});"
        "});\n"
        "</script>\n"
    )


def mermaid_bootstrap() -> str:
    """Mermaid 的 ESM 引导：只渲染本工具产出的 <pre class="mermaid">。"""
    return (
        '<script type="module">\n'
        f"import mermaid from '{MERMAID_ESM}';\n"
        "mermaid.initialize({startOnLoad:false});\n"
        "try{await mermaid.run({querySelector:'pre.mermaid[data-md2html-mermaid]'});}catch(e){}\n"
        "</script>\n"
    )


def build_head(math: bool, mermaid: bool) -> str:
    """拼出要插进 <head> 的资源标签；两个都关时返回空串。"""
    parts: list[str] = []
    if math:
        parts.append(katex_head())
    return "".join(parts)


def build_tail(math: bool, mermaid: bool) -> str:
    """拼出要放在 </body> 前的引导脚本；两个都关时返回空串。"""
    parts: list[str] = []
    if math:
        parts.append(katex_bootstrap())
    if mermaid:
        parts.append(mermaid_bootstrap())
    return "".join(parts)
