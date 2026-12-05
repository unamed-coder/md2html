"""命令行入口：md2html convert。

设计取舍：GFM 与三个自研扩展（Obsidian Callout / Mermaid / KaTeX）
一律常开，不再提供关闭开关；前端资源也总是注入，保证产物双击即渲染。
因此这里只剩「真正影响输出」的选项。
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Annotated

import typer

from ._version import __version__
from .core import DEFAULT_PLUGINS, EXTENSIONS, RenderOptions, convert

app = typer.Typer(
    name="md2html",
    help="把 Markdown 转成 HTML 的小工具。",
    no_args_is_help=True,
    add_completion=False,
)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"md2html {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option("--version", "-V", help="显示版本号后退出。", callback=_version_callback, is_eager=True),
    ] = False,
) -> None:
    """md2html —— Markdown 转 HTML。"""


InputArg = Annotated[
    str,
    typer.Argument(help="输入文件路径；传 - 表示从标准输入读取。"),
]
OutputOpt = Annotated[
    Path | None,
    typer.Option("--output", "-o", help="输出文件路径；省略则写到标准输出。", dir_okay=False),
]
FullOpt = Annotated[
    bool,
    typer.Option("--full/--fragment", help="输出完整 HTML5 页面，还是只输出片段（默认片段）。"),
]
EscapeOpt = Annotated[
    bool,
    typer.Option("--escape-html/--keep-html", help="转义输入中的原始 HTML（默认原样保留）。"),
]
HardWrapOpt = Annotated[
    bool,
    typer.Option("--hard-wrap", help="把单个换行渲染成 <br>。"),
]
TitleOpt = Annotated[
    str,
    typer.Option("--title", help="--full 模式下使用的 <title>。"),
]
SheetsOpt = Annotated[
    list[Path] | None,
    typer.Option(
        "--style-sheets",
        help="外部样式表文件路径，可重复传入；文件内容内联进 <head>，"
        "按给定顺序排在内置样式之后。只在 --full 下生效。",
        exists=True,
        dir_okay=False,
        readable=True,
        path_type=Path,
    ),
]
StyleOpt = Annotated[
    list[str] | None,
    typer.Option(
        "--style",
        help="附加样式表路径或 URL，可重复传入；按给定顺序在内置样式之后注入。"
        "只在 --full 下生效。内置主题可用名字：obsidian。",
    ),
]


@app.command("convert")
def convert_cmd(
    input: InputArg,
    output: OutputOpt = None,
    full: FullOpt = False,
    escape_html: EscapeOpt = False,
    hard_wrap: HardWrapOpt = False,
    title: TitleOpt = "Converted Document",
    style: StyleOpt = None,
    style_sheets: SheetsOpt = None,
) -> None:
    """把 Markdown 文件（或 stdin）转成 HTML。

    始终启用：GFM（表格/任务列表/脚注/删除线）、Obsidian Callout、
    Mermaid 代码块、KaTeX 公式，并注入对应的前端资源。
    """
    text = _read_input(input)
    options = RenderOptions(
        escape=escape_html,
        hard_wrap=hard_wrap,
        full_document=full,
        title=title,
        styles=style or [],
        sheets=tuple(str(p) for p in (style_sheets or [])),
    )
    html = convert(text, options)

    if output is None:
        typer.echo(html, nl=False)
        return

    output.write_text(html, encoding="utf-8")
    typer.echo(f"written: {output} ({len(html.encode('utf-8'))} bytes")


@app.command("plugins")
def plugins_cmd() -> None:
    """列出启用的扩展语法：内置 GFM 插件与本工具自研扩展。"""
    typer.echo("[builtin]")
    for name in DEFAULT_PLUGINS:
        typer.echo(f"  {name}")
    typer.echo("[extension]")
    for name, func in EXTENSIONS.items():
        typer.echo(f"  {name}  ({func.__module__})")


def _read_input(source: str) -> str:
    if source == "-":
        return sys.stdin.read()
    path = Path(source)
    if not path.exists():
        typer.echo(f"error: 找不到输入文件 {path}", err=True)
        raise typer.Exit(code=2)
    if not path.is_file():
        typer.echo(f"error: {path} 不是普通文件", err=True)
        raise typer.Exit(code=2)
    return path.read_text(encoding="utf-8")


if __name__ == "__main__":  # pragma: no cover
    app()
