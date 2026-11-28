"""Markdown -> HTML 转换核心。

这一层只依赖 mistune，不认识 CLI，也不做 IO，方便单独测试。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import mistune

DEFAULT_PLUGINS: tuple[str, ...] = (
    "table",
    "strikethrough",
    "task_lists",
    "footnotes",
)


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

    @property
    def plugins(self) -> tuple[str, ...]:
        return DEFAULT_PLUGINS if self.gfm else ()


def create_converter(options: RenderOptions):
    """按选项构造一个可复用的 mistune Markdown 实例。"""
    return mistune.create_markdown(
        escape=options.escape,
        hard_wrap=options.hard_wrap,
        plugins=list(options.plugins) or None,
    )


def convert(text: str, options: RenderOptions | None = None) -> str:
    """把 Markdown 文本转成 HTML 字符串。"""
    opts = options or RenderOptions()
    converter = create_converter(opts)
    body = converter(text)
    if opts.full_document:
        return wrap_document(body, opts.title)
    return body


def wrap_document(body: str, title: str) -> str:
    """把 HTML 片段包成一个最小可用的 HTML5 页面。"""
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{mistune.escape(title, quote=False)}</title>\n"
        "</head>\n"
        "<body>\n"
        f"{body}\n"
        "</body>\n"
        "</html>\n"
    )


def available_plugins() -> Iterable[str]:
    """当前 mistune 版本里可以直接按名字启用的插件。"""
    return DEFAULT_PLUGINS
