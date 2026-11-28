"""命令行入口：md2html convert。"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Annotated

import typer

from ._version import __version__
from .core import DEFAULT_PLUGINS, RenderOptions, convert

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
NoGfmOpt = Annotated[
    bool,
    typer.Option("--no-gfm", help="关闭表格/任务列表/脚注/删除线等 GFM 扩展语法。"),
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


@app.command("convert")
def convert_cmd(
    input: InputArg,
    output: OutputOpt = None,
    full: FullOpt = False,
    no_gfm: NoGfmOpt = False,
    escape_html: EscapeOpt = False,
    hard_wrap: HardWrapOpt = False,
    title: TitleOpt = "Converted Document",
) -> None:
    """把 Markdown 文件（或 stdin）转成 HTML。"""
    text = _read_input(input)
    options = RenderOptions(
        escape=escape_html,
        hard_wrap=hard_wrap,
        gfm=not no_gfm,
        full_document=full,
        title=title,
    )
    html = convert(text, options)

    if output is None:
        typer.echo(html, nl=False)
        return

    output.write_text(html, encoding="utf-8")
    typer.echo(f"written: {output} ({len(html.encode('utf-8'))} bytes")


@app.command("plugins")
def plugins_cmd() -> None:
    """列出当前启用的扩展语法插件。"""
    for name in DEFAULT_PLUGINS:
        typer.echo(name)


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
