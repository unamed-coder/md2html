# md2html

把 Markdown 文件转换成**单个自包含 HTML 文件**的命令行工具。
输出的 HTML 内联了全部 CSS（含代码高亮样式），无外部依赖，双击即可在浏览器中打开或直接分享。

## 特性

- 接收一个 CLI 参数（Markdown 路径），输出同名 `.html`
- 完整 HTML5 文档结构，非片段
- 基于 [Python-Markdown](https://python-markdown.github.io/) + [Pygments](https://pygments.org/)
- 支持：代码块语法高亮、GFM 表格、标题锚点、引用、列表嵌套
- 页面标题自动取文档首个 H1，缺省时用文件名
- 无输入文件时报错并以退出码 1 结束，便于脚本调用

## 安装

```bash
uv sync
```

## 用法

```bash
# 输出 README.html（与输入同目录）
uv run md2html README.md

# 指定输出路径
uv run md2html examples/demo.md -o out.html

# 等价方式
uv run python -m md2html examples/demo.md

# 激活环境后可直接调用
source .venv/bin/activate
md2html examples/demo.md
```

## 项目结构

```
md2html/
├── pyproject.toml            # 元数据、依赖、脚本入口
├── uv.toml                   # 镜像源配置
├── src/md2html/
│   ├── __init__.py           # 公开 API：convert / convert_file
│   ├── __main__.py           # python -m md2html 入口
│   ├── cli.py                # 参数解析与退出码
│   ├── converter.py          # 核心转换逻辑（纯逻辑，不碰 CLI）
│   ├── template.py           # HTML 外壳 + 内嵌 CSS + 高亮样式
│   └── exceptions.py         # 自定义异常
├── tests/
│   ├── test_cli.py
│   └── test_converter.py
└── examples/
    └── demo.md               # 示例输入
```

分层原则：`cli.py` 只负责参数与 IO，`converter.py` 只负责转换，
`template.py` 只负责呈现——核心逻辑可脱离命令行单独测试。

## 作为库使用

```python
from md2html import convert, convert_file

html = convert("# 你好", title="标题")
out = convert_file("doc.md", "doc.html")
```

## 测试

```bash
uv run pytest
```

## 依赖

| 库 | 用途 |
| --- | --- |
| markdown | Markdown → HTML 转换及扩展 |
| pygments | 代码块语法高亮 |
