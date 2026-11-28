"""HTML 外壳模板与内嵌样式。

负责把 Markdown 转换后的正文片段包装成一个**完整、自包含**的 HTML 文档
（内联 CSS，无外部依赖，双击即可在浏览器打开）。
"""

from pygments.formatters import HtmlFormatter

# 页面基础样式：居中阅读列 + 排版
_BASE_CSS = """
:root {
  --fg: #1f2328;
  --muted: #656d76;
  --border: #d0d7de;
  --bg-code: #f6f8fa;
  --accent: #0969da;
}
* { box-sizing: border-box; }
body {
  max-width: 820px;
  margin: 3rem auto;
  padding: 0 1.25rem;
  color: var(--fg);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI",
               "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif;
  font-size: 16px;
  line-height: 1.75;
}
h1, h2, h3, h4 { line-height: 1.3; margin: 1.6em 0 0.6em; }
h1 { font-size: 2em; border-bottom: 1px solid var(--border); padding-bottom: .3em; }
h2 { font-size: 1.5em; border-bottom: 1px solid var(--border); padding-bottom: .3em; }
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
blockquote {
  margin: 1em 0; padding: .4em 1em;
  color: var(--muted); border-left: 4px solid var(--border);
}
code {
  background: var(--bg-code); border-radius: 6px;
  padding: .2em .4em; font-size: .9em;
  font-family: "SFMono-Regular", Consolas, "Liberation Mono", monospace;
}
pre {
  background: var(--bg-code); padding: 1em; border-radius: 8px;
  overflow-x: auto; line-height: 1.5;
}
pre code { background: none; padding: 0; }
table { border-collapse: collapse; width: 100%; margin: 1em 0; }
th, td { border: 1px solid var(--border); padding: .5em .75em; }
th { background: var(--bg-code); }
img { max-width: 100%; }
hr { border: none; border-top: 1px solid var(--border); margin: 2em 0; }
"""

_PAGE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
{base_css}
{highlight_css}
</style>
</head>
<body>
{body}
</body>
</html>
"""


def render(body: str, title: str) -> str:
    """把正文 HTML 片段包装成完整 HTML 文档。

    Parameters
    ----------
    body : Markdown 转换后的 HTML 正文
    title : 页面 <title>，通常取文件名

    Returns
    -------
    完整的 HTML 字符串
    """
    # Pygments 代码块配色，只取 <style> 里的规则
    highlight_css = HtmlFormatter(style="friendly").get_style_defs(".codehilite")
    return _PAGE.format(
        title=_escape(title),
        base_css=_BASE_CSS.strip(),
        highlight_css=highlight_css,
        body=body,
    )


def _escape(text: str) -> str:
    """转义标题里的特殊字符，避免破坏 <title>。"""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
