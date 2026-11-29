"""Obsidian Callout 插件。

语法（Obsidian 官方形式）::

    > [!note] 标题
    > 正文第一行
    > 正文第二行

折叠变体 ``> [!faq]- 折叠`` / ``> [!faq]+ 默认展开`` 也识别；折叠态用原生
<details>/<summary>，无需 JS 即可展开收起。

实现要点：mistune 的 block_quote 规则排在 callout 之前，所以本插件必须
用 before="block_quote" 抢先匹配；匹配失败返回 None 让位给普通引用。
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any, Match

from mistune import escape

if TYPE_CHECKING:
    from mistune import BaseRenderer, BlockState, Markdown

#: 类型名允许字母数字与横线，Obsidian 里自定义类型也符合这个集合
_TYPE_RE = r"[A-Za-z][A-Za-z0-9\-]*"
# 必须是 str，不能 re.compile：mistune 会把所有块规则的 pattern 拼成一个大正则，
# 传 Pattern 对象会被 str() 成 "re.compile('...')"，那些括号直接把拼接结果弄坏。
# 同理命名组只用本插件真要取值的几个，重名会 re.error。
CALLOUT_PATTERN: str = (
    r"^(?: {0,3})> \[!(?P<type>" + _TYPE_RE + r")](?P<fold>[-+]?)[ \t]*(?P<title>[^\n]*)\n?"
)

#: Obsidian 内置类型 -> 图标 + 主题色。未知类型回退到 note。
BUILTIN: dict[str, tuple[str, str]] = {
    "note": ("📝", "#448aff"),
    "abstract": ("📄", "#00b0ff"),
    "info": ("ℹ️", "#00bcd4"),
    "todo": ("✅", "#009688"),
    "tip": ("💡", "#00c853"),
    "success": ("✔️", "#64dd17"),
    "question": ("❓", "#ff9100"),
    "warning": ("⚠️", "#ffab00"),
    "failure": ("❌", "#ff5252"),
    "danger": ("⚡", "#ff1744"),
    "bug": ("🐞", "#f50057"),
    "example": ("📊", "#7c4dff"),
    "quote": ("❞", "#9e9e9e"),
}


def _meta(name: str) -> tuple[str, str]:
    return BUILTIN.get(name.lower(), ("📝", "#448aff"))


def _strip_quote_prefix(line: str) -> str | None:
    """去掉一层引用前缀；不是引用行则返回 None。"""
    text = line.lstrip()
    if not text.startswith(">"):
        return None
    text = text[1:]
    if text.startswith(" "):
        text = text[1:]
    return text.rstrip("\n")


#: 空行之后如果下一行是这些块起始语法，就认为属于新块、本次 callout 结束。
#: 注意这只是与常见行为接近的近似规则，未跑 CommonMark 一致性套件。
#: 用的是 mistune 自己的规则 pattern，行为与内置 block_quote 对齐，不另造语法。
_BREAK_RULE_NAMES = ("fenced_code", "list", "block_html", "indent_code", "block_quote")
_BREAK_PATTERN: str = "^(?:" + "|".join(
    rf"(?P<brk_{i}>{_BREAK})" for i, _BREAK in enumerate(_BREAK_RULE_NAMES)
) + ")"
#: 编译一次即可：这些 pattern 都是静态的
_BREAK_RE = re.compile(_BREAK_PATTERN, re.MULTILINE)
#: callout 头部行（含 '>' 前缀）。CALLOUT_PATTERN 末尾的 \n? 在这里不能要。
CALLOUT_HEAD_RE = re.compile(r"^ {0,3}> \[!" + _TYPE_RE + r"]", re.MULTILINE)


def _starts_block(raw: str) -> bool:
    """空行之后的这一行，是否本身就是一个新块的开头（引用、列表、代码块…）。"""
    text = _strip_quote_prefix(raw)
    if text is None:
        return False
    if _BREAK_RE.match(text):
        return True
    # callout 头部：它就是一行以 [!type] 开头的引用
    return CALLOUT_HEAD_RE.match(raw) is not None


def parse_callout(block: "Any", m: Match[str], state: "BlockState") -> int | None:
    header_end = state.find_line_end_at(m.end() - 1) if m.end() < state.cursor_max else m.end()
    pos = header_end
    # 每个元素是「一行正文文本」或 None（代表一个空行）。用 None 占位而不是直接
    # 拼 "\n"，是为了能在收尾时决定末尾空行归谁（见下方 cut 计算）。
    segments: list[str | None] = []
    folded = m.group("fold") == "-"

    while pos < state.cursor_max:
        raw = state.get_line(pos)
        content = _strip_quote_prefix(raw)
        if content is None:
            if not raw.strip() and _starts_block(state.get_line(pos + len(raw))):
                # CommonMark Example 249：空行之后出现能另起一个块的行时，
                # 空行必须留给外层解析器当块分隔符，本次 callout 到此为止。
                # 少了这一步，紧挨着写的两个 callout 会被并成一个。
                break
            if not raw.strip():
                segments.append(None)
                pos += len(raw)
                continue
            break
        segments.append(content)
        pos += len(raw)

    # 末尾连续空行不算正文：截断在此处，让外层解析器从空行处重新匹配。
    # 这一步不能省：外层把返回值当成「整个 callout 的结束位置」，若把空行一起
    # 吃掉，紧挨着写的下一个 callout（或普通引用）就会被并进本次正文里。
    cut = len(segments)
    while cut > 0 and segments[cut - 1] is None:
        cut -= 1
    body_lines = [s for s in segments[:cut] if s is not None]
    if cut < len(segments):
        # cut 之前共有 cut 个「非空行 + 空行」行组，每组占一行正文加若干空行。
        # 这里不需要精确行号：只要把 pos 退回末尾空行之前即可，外层会从空行重新匹配。
        pos = header_end + cut

    ctype = m.group("type")
    icon, color = _meta(ctype)
    title = m.group("title").strip()

    inner_src = "\n".join(body_lines).strip()
    if inner_src:
        child = state.child_state(inner_src + "\n")
        block.parse(child)
        children = child.tokens
    else:
        children = []

    state.append_token(
        {
            "type": "callout",
            "children": children,
            "attrs": {
                "type": ctype,
                "title": title,
                "icon": icon,
                "color": color,
                "fold": "open" if folded else "",
            },
        }
    )
    return pos


def render_callout(renderer: "BaseRenderer", text: str, type: str, title: str,  # noqa: A002
                   icon: str, color: str, fold: str) -> str:
    """渲染成 <details>/<div> + 数据属性，样式留给调用方的 CSS。

    注意 mistune 的转义 API：文本用模块级 ``mistune.escape``，属性值用
    ``renderer.escape_attribute``。renderer 上并没有 ``.escape`` 方法。
    """
    attrs = (
        ' class="md2html-callout"'
        f' data-callout="{renderer.escape_attribute(type)}"'
        f' style="--callout-color:{renderer.escape_attribute(color)}"'
    )
    label = title or escape(type, quote=False)
    head = (
        '<div class="md2html-callout-title">'
        f'<span class="md2html-callout-icon">{icon}</span>'
        f'<span class="md2html-callout-label">{label}</span>'
        "</div>"
    )
    body = f'<div class="md2html-callout-content">{text}</div>'
    if fold:  # 折叠态用原生 <details>/<summary>，无需 JS 即可展开收起
        return f"<details{attrs} {fold}><summary>{head}</summary>{body}</details>"
    return f"<div{attrs}>{head}{body}</div>"


def callout(md: "Markdown") -> None:
    md.block.register("callout", CALLOUT_PATTERN, parse_callout, before="block_quote")
    if md.renderer and md.renderer.NAME == "html":
        md.renderer.register("callout", render_callout)
