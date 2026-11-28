"""md2html —— 把 Markdown 转成 HTML 的 CLI 与库。"""

from ._version import __version__
from .cli import app
from .core import DEFAULT_PLUGINS, RenderOptions, convert, wrap_document

__all__ = ["app", "convert", "wrap_document", "RenderOptions", "DEFAULT_PLUGINS", "__version__"]


def main() -> None:
    app()
