"""Markdown -> HTML 转换核心。

这一层只依赖 mistune，不认识 CLI，也不做 IO，方便单独测试。

扩展一律常开：GFM 插件 + 三个自研扩展（Callout / Mermaid / KaTeX），
前端资源也总是注入，所以 RenderOptions 里没有它们的开关。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable

import mistune

from .assets import SCOPE_CLASS, build_head, build_tail
from .logging import get_logger
from .plugins.callout import callout
from .plugins.math import math
from .plugins.mermaid import mermaid

log = get_logger("core")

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
    #: 输出完整 HTML5 文档，而不只是片段
    full_document: bool = False
    title: str = "Converted Document"

    #: 附加样式表：文件路径（内联进 <head>）或 URL（<link>），
    #: 也接受内置主题名（当前有 "obsidian"）。按给定顺序在内置样式之后注入。
    styles: tuple[str, ...] = ()
    #: 外部样式表文件路径，内容内联进 <head>，按给定顺序在所有内置样式之后。
    #: 与 styles 的区别：只认本地文件、只内联，不会把名字当内置主题或 URL。
    sheets: tuple[str, ...] = ()

    @property
    def plugins(self) -> tuple[str, ...]:
        """GFM 风格的内置扩展，恒为全部启用。"""
        return DEFAULT_PLUGINS

    @property
    def extensions(self) -> tuple[str, ...]:
        """自研扩展名，恒为全部启用。"""
        return tuple(EXTENSIONS)


def create_converter(options: RenderOptions):
    """构造一个可复用的 mistune Markdown 实例。

    自研扩展以插件函数形式传入，内置 GFM 扩展以名字传入——mistune 的
    create_markdown 两种都接受，混在一个列表里即可。options 只影响
    escape / hard_wrap，插件集合固定。
    """
    plugin_specs: list = list(options.plugins)
    plugin_specs.extend(EXTENSIONS[name] for name in options.extensions)
    log.debug(
        "构造转换器: plugins=%s extensions=%s escape=%s hard_wrap=%s",
        options.plugins, options.extensions, options.escape, options.hard_wrap,
    )
    return mistune.create_markdown(
        escape=options.escape,
        hard_wrap=options.hard_wrap,
        plugins=plugin_specs or None,
    )


def convert(text: str, options: RenderOptions | None = None) -> str:
    """把 Markdown 文本转成 HTML 字符串。"""
    opts = options or RenderOptions()
    converter = create_converter(opts)
    body = converter(text)
    log.debug("正文转换完成: %d 字符 -> %d 字符 HTML", len(text), len(body))
    if opts.full_document:
        log.debug("包装为完整文档: title=%r 附加样式=%d 外部样式表=%d",
                  opts.title, len(opts.styles), len(opts.sheets))
        return wrap_document(body, opts.title, options=opts)
    log.debug("输出片段模式（同样注入前端资源）")
    return _inject_fragment(body, opts)


def _inject_fragment(body: str, options: RenderOptions) -> str:
    """片段模式也附带前端资源，保持「存成 .html 双击即渲染」。

    没有 <html> 可挂，就把 style/link 放在片段最前、引导脚本放在最后。
    浏览器对 body 外的 <link>/<style>/<script> 容错良好。
    """
    head = build_head(styles=options.styles, sheets=options.sheets)
    tail = build_tail()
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
            styles=opts.styles if opts else (),
            sheets=opts.sheets if opts else (),
        )
        if opts
        else ""
    )
    tail = build_tail() if opts else ""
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
