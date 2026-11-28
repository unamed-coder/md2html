"""核心转换逻辑：Markdown → 完整 HTML。

这一层只做纯转换，不关心 CLI 参数；IO 由调用方触发，
便于单独测试。
"""

import re
from pathlib import Path

import markdown

from .exceptions import InputFileError
from .template import render

# 使用的 Markdown 扩展：
#   fenced_code  - ``` 代码块
#   codehilite   - 交给 Pygments 做语法高亮
#   tables       - GFM 表格
#   toc          - 标题锚点
#   sane_lists   - 更合理的列表嵌套
#   nl2br        - 单换行转 <br>
_EXTENSIONS = [
    "fenced_code",
    "codehilite",
    "tables",
    "toc",
    "sane_lists",
    "nl2br",
]

_EXTENSION_CONFIGS = {
    "codehilite": {"guess_lang": True, "css_class": "codehilite"},
}


def convert(text: str, title: str = "Document") -> str:
    """把 Markdown 文本转换为完整 HTML 文档字符串。"""
    body = markdown.markdown(
        text,
        extensions=_EXTENSIONS,
        extension_configs=_EXTENSION_CONFIGS,
        output_format="html5",
    )
    return render(body, title=title)


def convert_file(input: Path, output: Path | None = None) -> Path:
    """读取 Markdown 文件，写出同名（或指定）的 HTML 文件。

    Parameters
    ----------
    input : 输入的 .md 路径
    output : 输出 .html 路径；为 None 时与输入同名、同目录

    Returns
    -------
    实际写出的 HTML 文件路径
    """
    input = Path(input)

    if not input.exists():
        raise InputFileError(f"找不到文件: {input}")
    if not input.is_file():
        raise InputFileError(f"不是文件: {input}")

    text = input.read_text(encoding="utf-8")
    html = convert(text, title=extract_h1(text) or _derive_title(input))

    out = Path(output) if output else input.with_suffix(".html")
    out.write_text(html, encoding="utf-8")
    return out


def _derive_title(path: Path) -> str:
    """从文件名推导页面标题：取首个 H1 优先，否则用文件名。"""
    return path.stem or "Document"


def extract_h1(text: str) -> str | None:
    """提取 Markdown 中的首个一级标题，供 CLI 用作页面标题。"""
    match = re.search(r"^#\s+(.+?)\s*$", text, re.MULTILINE)
    return match.group(1).strip() if match else None
