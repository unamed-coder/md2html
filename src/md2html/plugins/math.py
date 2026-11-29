"""KaTeX 数学公式插件：行内 $...$ 与块级 $$...$$。

服务端只负责把源码放进 <span class="math"> / <div class="math"> 并转义，
实际排版交给前端 KaTeX auto-render。理由同 mermaid：服务端渲染需要
Node，超出本 CLI 定位。

避坑（都是 mistune 的硬约束）：
- pattern 必须是 str，不能 re.compile（会被拼进一个大正则）
- 命名组不能和其他规则重名
- token attrs 里不能有 "text" 键（与渲染方法位置参数冲突）
- 行内规则要 before="codespan"，否则 `$a$` 里的内容会被先当成普通文本；
  同时不能吃掉 `2 + $x$` 这种前面有非空格字符的情况（美元金额不误判）
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Match

from mistune import escape

if TYPE_CHECKING:
    from mistune import BaseRenderer, BlockState, InlineState, Markdown

# 块级：$$ ... $$，支持多行。必须出现在行首（允许缩进），否则「文字 $$x$$」
# 会被行内规则先匹配成空内容，导致吞掉后面的文本。
BLOCK_MATH: str = r"^(?: {0,3})\$\$(?P<block_math_body>[\s\S]*?)\$\$\s*(?:\n|$)"
# 行内：$ ... $，内部不能有换行，两端不能是数字（避免 5$ 和 $5 误判）
INLINE_MATH: str = r"(?<![$\w])\$(?P<inline_math_body>[^\n$]+?)\$(?![\d])"


def parse_block_math(block: "Any", m: Match[str], state: "BlockState") -> int | None:
    pos = m.end()
    body = m.group("block_math_body").strip()
    if not body:
        return None
    state.append_token({"type": "block_math", "attrs": {"code": body}})
    return pos


def parse_inline_math(inline: "Any", m: Match[str], state: "InlineState") -> int:
    body = m.group("inline_math_body").strip()
    if not body:
        return 0
    state.append_token({"type": "inline_math", "attrs": {"code": body}})
    return m.end()


def render_block_math(renderer: "BaseRenderer", code: str) -> str:
    return f'<div class="math">{escape(code, quote=False)}</div>\n'


def render_inline_math(renderer: "BaseRenderer", code: str) -> str:
    return f'<span class="math">{escape(code, quote=False)}</span>'


def math(md: "Markdown") -> None:
    md.block.register("block_math", BLOCK_MATH, parse_block_math, before="fenced_code")
    md.inline.register(
        "inline_math", INLINE_MATH, parse_inline_math, before="codespan", start_chars="$"
    )
    if md.renderer and md.renderer.NAME == "html":
        md.renderer.register("block_math", render_block_math)
        md.renderer.register("inline_math", render_inline_math)
