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
from .logging import get_logger, reset_cli_logging, setup_cli_logging

app = typer.Typer(
    name="md2html",
    help="把 Markdown 转成 HTML 的小工具。",
    no_args_is_help=True,
    add_completion=False,
)

log = get_logger("cli")

#: -v 累计次数上限。超过也按 DEBUG 处理，不再往下有更细的级别。
_MAX_VERBOSE = 2


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"md2html {__version__}")
        raise typer.Exit()


def _verbosity_callback(value: int) -> int:
    """-v 可重复（-vv = DEBUG）。与 -q 同时给出由 _check_quiet_verbose 拦下。"""
    return min(value, _MAX_VERBOSE)


def _check_quiet_verbose(verbose: int, quiet: bool) -> None:
    """-q 与 -v 互斥：同时给是用法错误，不是"后者覆盖前者"。

    静默覆盖会让脚本里的行为随参数顺序变化，难排查；直接报错更明确。
    """
    if quiet and verbose:
        raise typer.BadParameter(
            "-q 与 -v 不能同时使用（静默与详细是相反诉求）",
            param_hint="-q / -v",
        )


def _configure_logging(ctx: typer.Context, verbose: int, quiet: bool) -> None:
    """子命令共用：校验 -v/-q 互斥并接上日志，把日志路径存进 ctx.obj。"""
    _check_quiet_verbose(verbose, quiet)
    path = setup_cli_logging(verbose=verbose, quiet=quiet)
    ctx.ensure_object(dict)
    ctx.obj["log_path"] = path
    ctx.obj["quiet"] = quiet
    log.debug("md2html %s 启动，verbose=%d quiet=%s", __version__, verbose, quiet)


VerboseOpt = Annotated[
    int,
    typer.Option(
        "-v",
        "--verbose",
        count=True,
        help="详细输出，可重复（-v = INFO，-vv = DEBUG）。与 -q 互斥。",
        callback=_verbosity_callback,
        is_eager=True,
        flag_value=True,
    ),
]
QuietOpt = Annotated[
    bool,
    typer.Option(
        "-q",
        "--quiet",
        help="静默：等价于 --log-level ERROR，只留错误。与 -v 互斥。",
        is_eager=True,
        flag_value=True,
    ),
]


class _RootGroup(typer.core.TyperGroup):
    """让 -v / -q 写在子命令之后同样生效。

    click 的 MultiCommand 一旦识别出子命令，就把剩余选项全交给子命令解析，
    于是 `md2html convert -v` 会报 Usage 错误。这里在父类解析之前，先把
    属于根级的 -v / -q / --verbose / --quiet 从子命令的参数段里摘出来，
    交给根级 Option（唯一真相来源，定义在 main 上）处理。
    """

    _ROOT_FLAGS = frozenset({"-v", "--verbose", "-q", "--quiet"})

    @classmethod
    def _is_root_flag(cls, tok: str) -> bool:
        """判断一个 token 是否属于根级 -v/-q。

        需要额外认两种写法：`-vv`（重复短选项，等价 -v -v）与
        `--verbose=2`；前者 click 只在根级 Option 上展开，所以必须原样上提。
        """
        if tok.startswith("-") and not tok.startswith("--"):
            # 合并短选项：-vv / -vq 等，去掉前导 - 后逐字符判断
            body = tok.lstrip("-")
            return bool(body) and set(body) <= {"v", "q"}
        return tok.split("=")[0] in cls._ROOT_FLAGS

    def parse_args(self, ctx, args):
        hoisted: list[str] = []
        seen_cmd = False
        out: list[str] = []
        for tok in args:
            if not seen_cmd:
                if tok in self.commands:
                    seen_cmd = True
                out.append(tok)
                continue
            # 已进入子命令参数段：根级 flag 上提，其余留给子命令
            if self._is_root_flag(tok):
                hoisted.append(tok)
                continue
            out.append(tok)
        # 根级选项放回子命令名之前，由父类的根解析器消费
        args = hoisted + out
        return super().parse_args(ctx, args)


@app.callback(invoke_without_command=True, cls=_RootGroup)
def main(
    ctx: typer.Context,
    verbose: VerboseOpt = 0,
    quiet: QuietOpt = False,
    version: Annotated[
        bool,
        typer.Option("--version", "-V", help="显示版本号后退出。", callback=_version_callback, is_eager=True),
    ] = False,
) -> None:
    """md2html —— Markdown 转 HTML。

    日志同时写到 stderr 与日志文件（默认 ~/.cache/md2html/md2html.log，
    可用环境变量 MD2HTML_LOG_DIR 改位置）；文件里恒为 DEBUG，比控制台更细。
    """
    # 日志只在根回调配一次。-v/-q 设了 is_eager，先于子命令回调解析，
    # 所以写在子命令之后（md2html convert -v）同样生效；子命令不重复配置、不重复接参。
    _configure_logging(ctx, verbose, quiet)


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
    ctx: typer.Context,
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
    log.debug("convert 开始: input=%s output=%s full=%s", input, output, full)
    text = _read_input(input)
    log.debug("输入读取完成: %d 字符", len(text))

    options = RenderOptions(
        escape=escape_html,
        hard_wrap=hard_wrap,
        full_document=full,
        title=title,
        styles=style or [],
        sheets=tuple(str(p) for p in (style_sheets or [])),
    )
    html = convert(text, options)
    log.info(
        "转换完成: %s -> %s（%d 字符 -> %d 字节，%s）",
        input,
        output or "<stdout>",
        len(text),
        len(html.encode("utf-8")),
        "完整文档" if full else "片段",
    )

    if output is None:
        # 产物走 stdout，日志一律 stderr，所以重定向不会把日志混进 HTML。
        typer.echo(html, nl=False)
        _note_log_path(ctx)
        return

    output.write_text(html, encoding="utf-8")
    typer.echo(f"written: {output} ({len(html.encode('utf-8'))} bytes")
    log.debug("已写出: %s", output)
    _note_log_path(ctx)


def _note_log_path(ctx: typer.Context) -> None:
    """跑完在控制台末尾吱一声，告诉用户日志落在哪。

    只在有东西可说时说：--quiet 时闭嘴（那就是它的语义），
    日志文件没建起来时也闭嘴（说一个不存在的路径没意义）。
    """
    if ctx.obj is None:
        return
    path = ctx.obj.get("log_path")
    if path is None:
        return
    if ctx.obj.get("quiet"):
        return
    typer.echo(f"log: {path}", err=True)


@app.command("plugins")
def plugins_cmd(
    ctx: typer.Context,
) -> None:
    """列出启用的扩展语法：内置 GFM 插件与本工具自研扩展。"""
    typer.echo("[builtin]")
    for name in DEFAULT_PLUGINS:
        typer.echo(f"  {name}")
    typer.echo("[extension]")
    for name, func in EXTENSIONS.items():
        typer.echo(f"  {name}  ({func.__module__})")
    log.debug("plugins 列出完毕: 内置 %d 项，自研 %d 项", len(DEFAULT_PLUGINS), len(EXTENSIONS))
    _note_log_path(ctx)


def _read_input(source: str) -> str:
    if source == "-":
        log.debug("从 stdin 读取")
        return sys.stdin.read()
    path = Path(source)
    if not path.exists():
        log.error("输入文件不存在: %s", path)
        typer.echo(f"error: 找不到输入文件 {path}", err=True)
        raise typer.Exit(code=2)
    if not path.is_file():
        log.error("输入不是普通文件: %s", path)
        typer.echo(f"error: {path} 不是普通文件", err=True)
        raise typer.Exit(code=2)
    return path.read_text(encoding="utf-8")


if __name__ == "__main__":  # pragma: no cover
    app()
