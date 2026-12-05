"""命令行入口：md2html convert。

输出约定：产物走 stdout（可重定向、可管道），日志一律走 stderr。
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Annotated

import typer

from ._version import __version__
from .core import DEFAULT_PLUGINS, EXTENSIONS, RenderOptions, convert
from .logging import get_logger, setup_logging

log = get_logger(__name__)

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
CalloutsOpt = Annotated[
    bool,
    typer.Option("--callouts/--no-callouts", help="识别 Obsidian Callout（> [!note] 提示块），默认开。"),
]
MermaidOpt = Annotated[
    bool,
    typer.Option("--mermaid/--no-mermaid", help="把 ```mermaid 代码块交给前端 mermaid.js 画图，默认开。"),
]
MathOpt = Annotated[
    bool,
    typer.Option("--math/--no-math", help="把 $...$ / $$...$$ 交给前端 KaTeX 排版，默认开。"),
]
AssetsOpt = Annotated[
    bool,
    typer.Option(
        "--assets/--no-assets",
        help="注入 KaTeX/Mermaid 的 CDN 资源与引导脚本，默认开。"
        "把片段嵌进自有页面时关掉，避免重复加载。",
    ),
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

# --- 日志开关 ------------------------------------------------------------
VerboseOpt = Annotated[
    bool,
    typer.Option("--verbose", "-v", help="输出 DEBUG 级诊断：启用了哪些扩展、注入了哪些资源。"),
]
QuietOpt = Annotated[
    bool,
    typer.Option("--quiet", "-q", help="只保留错误与告警。不压制 error 行，退出码不变。"),
]
LogFileOpt = Annotated[
    Path | None,
    typer.Option(
        "--log-file",
        help="把日志同时追加写入该文件（固定 DEBUG 级并带时间戳），便于事后排查。",
        dir_okay=False,
        path_type=Path,
    ),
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
    callouts: CalloutsOpt = True,
    mermaid: MermaidOpt = True,
    math: MathOpt = True,
    assets: AssetsOpt = True,
    style: StyleOpt = None,
    style_sheets: SheetsOpt = None,
    verbose: VerboseOpt = False,
    quiet: QuietOpt = False,
    log_file: LogFileOpt = None,
) -> None:
    """把 Markdown 文件（或 stdin）转成 HTML。"""
    setup_logging(verbose=verbose, quiet=quiet, log_file=log_file)
    log.debug("md2html %s，verbose=%s quiet=%s", __version__, verbose, quiet)

    text = _read_input(input)
    options = RenderOptions(
        escape=escape_html,
        hard_wrap=hard_wrap,
        gfm=not no_gfm,
        full_document=full,
        title=title,
        callouts=callouts,
        mermaid=mermaid,
        math=math,
        assets=assets,
        styles=style or [],
        sheets=tuple(str(p) for p in (style_sheets or [])),
    )

    started = time.perf_counter()
    html = convert(text, options)
    elapsed = (time.perf_counter() - started) * 1000

    if output is None:
        typer.echo(html, nl=False)
        log.progress("转换完成：%d 字符，%.1f ms，已写到 stdout", len(html), elapsed)
        return

    _write_output(output, html)
    log.progress(
        "written: %s（%d 字节，%d 字符，%.1f ms）",
        output,
        len(html.encode("utf-8")),
        len(html),
        elapsed,
    )


@app.command("plugins")
def plugins_cmd(
    verbose: VerboseOpt = False,
    quiet: QuietOpt = False,
    log_file: LogFileOpt = None,
) -> None:
    """列出可用的扩展语法：内置 GFM 插件与本工具自研扩展。"""
    setup_logging(verbose=verbose, quiet=quiet, log_file=log_file)
    log.debug("列出插件清单")
    typer.echo("[builtin]")
    for name in DEFAULT_PLUGINS:
        typer.echo(f"  {name}")
    typer.echo("[extension]")
    for name, func in EXTENSIONS.items():
        typer.echo(f"  {name}  ({func.__module__})")


def _write_output(output: Path, html: str) -> None:
    """写产物文件。失败记一条 error 并以退出码 2 结束。"""
    try:
        output.write_text(html, encoding="utf-8")
    except OSError as exc:
        log.error("写不进 %s: %s", output, exc.strerror)
        raise typer.Exit(code=2) from None


def _read_input(source: str) -> str:
    if source == "-":
        log.info("从 stdin 读取")
        return sys.stdin.read()
    path = Path(source)
    if not path.exists():
        log.error("找不到输入文件 %s", path)
        raise typer.Exit(code=2)
    if not path.is_file():
        log.error("%s 不是普通文件", path)
        raise typer.Exit(code=2)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        log.error("读不了 %s: %s", path, exc.strerror)
        raise typer.Exit(code=2) from None
    except UnicodeDecodeError:
        log.error("%s 不是 UTF-8 文本，无法解码", path)
        raise typer.Exit(code=2) from None
    log.info("读取 %s（%d 字符）", path, len(text))
    return text


if __name__ == "__main__":  # pragma: no cover
    app()
