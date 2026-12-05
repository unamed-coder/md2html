"""Markdown -> HTML 转换核心。

这一层只依赖 mistune，不认识 CLI，也不做 IO，方便单独测试。
诊断通过 logging 交出（见 logging.py），不直接写终端。
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Iterable

import mistune

from .assets import SCOPE_CLASS, build_head, build_tail
from .logging import get_logger
from .plugins.callout import callout
from .plugins.math import math
from .plugins.mermaid import mermaid

log = get_logger(__name__)
#: mistune 内置、可按名字启用的 GFM 风格扩展
DEFAULT_PLUGINS: tuple[str, ...] = (
    "table",
    "strikethrough",
    "task_lists",
    "footnotes",
)

#: 本工具自研扩展。名字 -> 插件函数，供 plugins 命令与测试列举
EXTENSIONS: dict[str, Callable[[mistune.Markdown], None]] = {
    "callouts": callout,
    "mermaid": mermaid,
    "math": math,
}


@dataclass(frozen=True)
class RenderOptions:
    """转换开关。"""

    #: False = 原样保留文档里的 HTML 标签；True = 转义成纯文本
    escape: bool = False
    #: 单个换行是否直接变成 <br>
    hard_wrap: bool = False
    #: 是否启用 GFM 风格的扩展语法（表格、任务列表、脚注、删除线）
    gfm: bool = True
    #: 输出完整 HTML5 文档，而不只是片段
    full_document: bool = False
    title: str = "Converted Document"

    #: Obsidian Callout（> [!note] 提示块）。改变 HTML 结构本身
    callouts: bool = True
    #: Mermaid 代码块 -> <pre class="mermaid">，由前端画图
    mermaid: bool = True
    #: KaTeX 公式：$...$ / $$...$$ 标记为 .math，由前端排版
    math: bool = True
    #: 是否在输出里注入 KaTeX/Mermaid 的 CDN 资源与引导脚本。
    #: 默认注入，保证产物双击可看；嵌进自有页面时关掉
    assets: bool = True
    #: 附加样式表：文件路径（内联进 <head>）或 URL（<link>），
    #: 也接受内置主题名（当前有 "obsidian"）。按给定顺序在内置样式之后注入。
    styles: tuple[str, ...] = ()
    #: 外部样式表文件路径，内容内联进 <head>，按给定顺序在所有内置样式之后。
    #: 与 styles 的区别：只认本地文件、只内联，不会把名字当内置主题或 URL。
    sheets: tuple[str, ...] = ()

    @property
    def plugins(self) -> tuple[str, ...]:
        return DEFAULT_PLUGINS if self.gfm else ()

    @property
    def extensions(self) -> tuple[str, ...]:
        """按开关收集自研扩展名。"""
        names: list[str] = []
        if self.callouts:
            names.append("callouts")
        if self.mermaid:
            names.append("mermaid")
        if self.math:
            names.append("math")
        return tuple(names)


def create_converter(options: RenderOptions):
    """按选项构造一个可复用的 mistune Markdown 实例。

    自研扩展以插件函数形式传入，内置 GFM 扩展以名字传入——mistune 的
    create_markdown 两种都接受，混在一个列表里即可。
    """
    plugin_specs: list = list(options.plugins)
    plugin_specs.extend(EXTENSIONS[name] for name in options.extensions)
    return mistune.create_markdown(
        escape=options.escape,
        hard_wrap=options.hard_wrap,
        plugins=plugin_specs or None,
    )


def convert(text: str, options: RenderOptions | None = None) -> str:
    """把 Markdown 文本转成 HTML 字符串。"""
    opts = options or RenderOptions()
    _log_setup(opts)

    started = time.perf_counter()
    converter = create_converter(opts)
    body = converter(text)
    log.debug("解析完成：正文 %d 字符，%.1f ms", len(body), _ms(started))

    if opts.full_document:
        out = wrap_document(body, opts.title, options=opts)
        log.debug("包装为完整文档（title=%r）", opts.title)
        return out
    if opts.assets:
        out = _inject_fragment(body, opts)
        log.debug("片段模式已注入前端资源")
        return out
    return body


def _log_setup(opts: RenderOptions) -> None:
    """把本次转换的配置摊开成 DEBUG 行。

    这几条只在 --verbose 或 --log-file 里出现，默认静默——正是排查
    「为什么没渲染/为什么结构不对」时最先要问的信息。
    """
    log.debug(
        "扩展：内置=%s 自研=%s",
        ",".join(opts.plugins) or "(无)",
        ",".join(opts.extensions) or "(无)",
    )
    log.debug(
        "选项：escape=%s hard_wrap=%s full=%s assets=%s styles=%d sheets=%d",
        opts.escape,
        opts.hard_wrap,
        opts.full_document,
        opts.assets,
        len(opts.styles),
        len(opts.sheets),
    )


def _ms(started: float) -> float:
    """距 started 的毫秒数，保留一位小数用于日志。"""
    return (time.perf_counter() - started) * 1000


def _inject_fragment(body: str, options: RenderOptions) -> str:
    """片段模式下附带前端资源。

    没有 <html> 可挂，就把 style/link 放在片段最前、引导脚本放在最后。
    浏览器对 body 外的 <link>/<style>/<script> 容错良好，而这样能保持
    「单文件、双击即渲染」的可用性。不需要时 --no-assets 关掉。
    """
    head = build_head(
        math=options.math, mermaid=options.mermaid, callouts=options.callouts
    )
    tail = build_tail(math=options.math, mermaid=options.mermaid)
    if not head and not tail:
        return body
    # CSS 全部规则收在 .md2html 下（见 assets.SCOPE_CLASS），片段没有外层节点
    # 可挂，就自己裹一层。少了它调色板变量全部失效，callout 会没有颜色。
    return f"{head}{_scope(body)}{tail}"


def wrap_document(body: str, title: str, options: RenderOptions | None = None) -> str:
    """把 HTML 片段包成一个可用的 HTML5 页面。

    ``options`` 给出时会把 KaTeX/Mermaid 的资源插进 <head> 与 </body> 前；
    不传则不注入，保持旧行为（纯静态页面）。
    """
    opts = options
    head_extra = (
        build_head(
            math=opts.math,
            mermaid=opts.mermaid,
            callouts=opts.callouts,
            styles=opts.styles if opts else (),
            sheets=opts.sheets if opts else (),
        )
        if opts
        else ""
    )
    tail = build_tail(math=opts.math, mermaid=opts.mermaid) if opts else ""
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{mistune.escape(title, quote=False)}</title>\n"
        f"{head_extra}"
        "</head>\n"
        "<body>\n"
        f'{_scope(body)}\n'
        f"{tail}"
        "</body>\n"
        "</html>\n"
    )


def _scope(body: str) -> str:
    """给正文套上作用域节点，让 .md2html 前缀的选择器能命中。"""
    return f'<div class="{SCOPE_CLASS}">\n{body}\n</div>'


def available_plugins() -> Iterable[str]:
    """当前可按名字启用的内置插件。"""
    return DEFAULT_PLUGINS
