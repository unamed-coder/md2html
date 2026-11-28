"""命令行入口。

用法::

    md2html README.md              # → README.html
    md2html doc.md -o out.html     # 指定输出
    python -m md2html doc.md       # 等价方式
"""

import argparse
import sys
from pathlib import Path

from . import __version__
from .converter import convert_file
from .exceptions import Md2HtmlError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="md2html",
        description="把 Markdown 文件转换成单个自包含 HTML 文件",
    )
    parser.add_argument("input", type=Path, help="输入的 Markdown (.md) 文件路径")
    parser.add_argument(
        "-o", "--output", type=Path, default=None,
        help="输出 HTML 路径（默认与输入同名、同目录）",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        out = convert_file(args.input, args.output)
    except Md2HtmlError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"读写失败: {exc}", file=sys.stderr)
        return 1

    print(f"已生成: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
