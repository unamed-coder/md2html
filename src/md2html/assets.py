"""前端资源注入：KaTeX 与 Mermaid 的 CDN 引用。

设计决定：服务端只输出带标记的 HTML（``<span class="math">``、
``<pre class="mermaid">``），排版画图一律交给浏览器加载 CDN 脚本完成。
所以这一层唯一职责是「往页面里加几行 link/script」，不下载也不内嵌库文件。

片段模式默认也注入（用户已确认）：``md2html x.md > out.html`` 双击即能
看到渲染结果。若把片段嵌进已有 KaTeX/Mermaid 的页面，用 --no-assets 关掉，
避免重复加载与 CSP 冲突。

不加 SRI（integrity）：用户明确认为太冗余。代价是 CDN 若被投毒，
浏览器不会拦下被篡改的脚本；这是有意的取舍，不是遗漏。
"""

from __future__ import annotations

from pathlib import Path

KATEX_VERSION = "0.16.9"
MERMAID_VERSION = "11"

#: 产物正文的作用域类名。callout.css 的每条规则都以它为前缀，
#: core._scope() 用它裹住正文——两处必须一致，改名字要同步改 CSS。
SCOPE_CLASS = "md2html"

#: Obsidian Callout 的样式表。与 plugins/callout.py 同目录，随包分发。
CALLOUT_CSS_PATH = Path(__file__).resolve().parent / "plugins" / "callout.css"

_CDN = "https://unpkg.com"

KATEX_CSS = f"{_CDN}/katex@{KATEX_VERSION}/dist/katex.min.css"
#: auto-render 只是扩展，它内部要调 katex.render()，本体必须先加载。
#: 漏掉这一行时 auto-render 静默失败，页面上的 $ 原样留着，没有任何报错。
KATEX_JS = f"{_CDN}/katex@{KATEX_VERSION}/dist/katex.min.js"
KATEX_AUTO_RENDER = f"{_CDN}/katex@{KATEX_VERSION}/dist/contrib/auto-render.min.js"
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
        f'<link rel="stylesheet" href="{KATEX_CSS}">\n'
        f'<script src="{KATEX_JS}" defer></script>\n'
        f'<script src="{KATEX_AUTO_RENDER}" defer></script>\n'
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


def _anchor_scope(css: str) -> str:
    """给每条规则的**首个** .md2html 选择器套上 :is()，使其以作用域根自身为准。

    只替换第一个出现处：后续出现的是真正的后代约束（如
    ".md2html .callout-content .callout" 的嵌套间距），必须保留。
    """
    out: list[str] = []
    for line in css.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("@") or stripped.startswith("/*") or "{" not in line:
            out.append(line)
            continue
        head, sep, tail = line.partition("{")
        replaced = head.replace(f".{SCOPE_CLASS}", f":is(.{SCOPE_CLASS})", 1)
        out.append(f"{replaced}{sep}{tail}")
    return "\n".join(out)


def callout_style() -> str:
    """内联 Obsidian Callout 的样式表。

    故意内联而不是给个 CDN 链接：Callout 是本文档自身的结构样式，
    外链会让它依赖网络和 jsdelivr 可用性，离线打开就变回一堆裸 div。
    体积约 5KB，换来的是「双击即所见」。
    """
    css = CALLOUT_CSS_PATH.read_text(encoding="utf-8").strip()
    # 把样式表锚在 .md2html 上，但不写成 ":where(.md2html){...}" 那种嵌套：
    # 样式表内部规则自带 .md2html 前缀，嵌套会展开成
    # ":where(.md2html) .md2html .callout"，要求 .md2html 嵌套在自身之内，
    # 永不命中，callout 会静默丢掉全部颜色。@scope 也不行——本沙盒的 Chrome
    # 尚不支持，整块规则被丢弃。
    # 这里改成逐条把首个 .md2html 换成 :is(.md2html)：外壳不存在时整条失配
    # （不污染宿主页面），存在时 :is() 不增加特异性，用户主题仍能覆盖。
    css = _anchor_scope(css)

    return f"<style>\n{css}\n</style>\n"


def build_head(math: bool, mermaid: bool, callouts: bool = True) -> str:
    """拼出要插进 <head> 的资源标签；全关时返回空串。

    ``callouts`` 只控制是否内联 Callout 的 CSS —— Callout 无需前端 JS，
    折叠靠原生 <details>，所以 tail 里没有它的脚本。
    """
    parts: list[str] = []
    if callouts:
        parts.append(callout_style())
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
