"""md2html — 把 Markdown 文件转换成单个自包含 HTML 文件。

公开 API
--------
convert : 转换 Markdown 文本为完整 HTML 字符串
convert_file : 读取 .md 文件并写出 .html 文件
"""

from .converter import convert, convert_file
from .exceptions import Md2HtmlError

__version__ = "0.1.0"

__all__ = ["convert", "convert_file", "Md2HtmlError", "__version__"]
