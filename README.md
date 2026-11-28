# md2html

把 Markdown 转成 HTML 的命令行小工具，基于 [mistune](https://mistune.lepture.com/) 解析、[typer](https://typer.tiangolo.com/) 做 CLI。

当前状态：**垂直切片 / MVP**——单条 `convert` 命令打通「读进来 → 转出去」，足够验证架构，尚不是完整产品。

## 安装

```bash
uv sync
```

## 用法

```bash
# 文件 -> stdout（默认只输出 HTML 片段）
uv run md2html convert examples/sample.md

# stdin -> 文件
cat examples/sample.md | uv run md2html convert - -o out.html

# 输出完整 HTML5 页面
uv run md2html convert examples/sample.md --full --title "我的文档"

# 关闭 GFM 扩展（表格 / 任务列表 / 脚注 / 删除线）
uv run md2html convert examples/sample.md --no-gfm

# 查看当前启用的扩展语法
uv run md2html plugins
```

### 选项

| 选项 | 说明 |
| --- | --- |
| `-o, --output <file>` | 输出到文件，省略则写 stdout |
| `--full / --fragment` | 完整 HTML5 页面 / 仅片段（默认片段） |
| `--no-gfm` | 关闭表格、任务列表、脚注、删除线 |
| `--escape-html / --keep-html` | 转义输入里的原始 HTML（默认原样保留） |
| `--hard-wrap` | 单个换行渲染成 `<br>` |
| `--title <text>` | `--full` 模式下的 `<title>` |

输入位置参数传 `-` 即从标准输入读取。

## 项目结构

```
src/md2html/
├── __init__.py     # 包入口，导出 convert / app
├── _version.py     # 版本号（独立模块，避免与 cli 循环导入）
├── cli.py          # typer 命令定义，只负责 IO 与参数解析
└── core.py         # mistune 封装，纯函数，不认识 CLI
tests/
├── test_core.py    # 转换逻辑单元测试
└── test_cli.py     # CLI 冒烟测试（CliRunner）
examples/sample.md  # 演示用样例
```

分层原则：`core` 不依赖 `cli`，所以换界面（比如以后加 HTTP 服务）不用动转换逻辑。

## 测试

```bash
uv run pytest
```

## 已知边界

- 不做语法高亮、不生成目录、不拷贝静态资源
- 原始 HTML 默认原样透出（等价于「输入可信」假设）；处理不可信输入时请加 `--escape-html`
- 未测 CommonMark 一致性套件，仅覆盖常用语法
