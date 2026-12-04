"""KaTeX 数学公式插件：行内 $...$ 与块级 $$...$$。

服务端只负责把源码放进 <span class="math"> / <div class="math"> 并转义，
实际排版由前端 assets.katex_bootstrap() 用 katex.render() 逐个节点完成。
理由同 mermaid：服务端渲染需要 Node，超出本 CLI 定位。

注意：节点文本里**不含** $ 定界符（这里已剥掉），所以前端必须用
katex.render() 直接渲染节点，不能交给 auto-render 的文本扫描——
那会在文本里找 $ 而零命中，导致公式静默不渲染。改这边的输出结构时
要同步看 assets.katex_bootstrap()。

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

# 行内：$ ... $。这里刻意做得比「见到一对 $ 就算」窄得多，采用 Obsidian /
# Pandoc 的窄规则，目的是让 "$5 和 $10" 这类金额永远保持纯文本：
#   1. 开 $ 后紧跟数字        -> 金额（$5），不算公式
#   2. 开 $ 后是空白          -> "costs $ 5" 不算公式
#   3. 闭 $ 前是空白          -> "$ x+1 $" 不算公式
#   4. 闭 $ 后紧跟数字        -> "$5 和 $10" 的闭美元不算数
# 左侧只排除 $ 本身（防止 **$x$** 的开美元被当成上一个的闭美元），
# 所以 a$bc$def、中文$...$测试 这类紧贴写法仍然有效。
# 已知取舍：$x$2 这种「公式紧跟数字」写不出来，会当纯文本。Obsidian 同样如此，
# 用一条金额安全换掉这个小众写法，划算。
INLINE_MATH: str = r"(?<!\$)\$(?P<inline_math_body>[^\n$]+?)\$(?![\$\d])"


def _is_currency_or_space(body: str) -> bool:
    """判断这次匹配是否其实是金额/带空格的伪公式，应当退回纯文本。

    规则 4（闭 $ 后紧跟数字）由 INLINE_MATH 末尾的 ``(?![$0-9])`` 承担，
    这里只需看 body 自身。
    """
    if not body or not body.strip():
        return True
    if body[0].isdigit():                          # 规则 1：$5
        return True
    if body[0].isspace() or body[-1].isspace():    # 规则 2、3：$ x $
        return True
    return False


def parse_block_math(block: "Any", m: Match[str], state: "BlockState") -> int | None:
    pos = m.end()
    body = m.group("block_math_body").strip()
    if not body:
        return None
    state.append_token({"type": "block_math", "attrs": {"code": body}})
    return pos


def parse_inline_math(inline: "Any", m: Match[str], state: "InlineState") -> int:
    """返回 0 表示「这次不算公式」，mistune 会把原文当普通文本留着。"""
    body = m.group("inline_math_body")
    if _is_currency_or_space(body):
        return 0
    state.append_token(
        {"type": "inline_math", "attrs": {"code": body.strip()}}
    )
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
