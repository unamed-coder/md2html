"""CLI 冒烟测试：用 CliRunner 跑真实命令，覆盖 stdin / 文件 / 输出文件 / 退出码。

关于 rich 首次导入：typer 生成 help 时惰性 import rich.markdown，某些环境
（含本沙盒）该导入要数秒，会拖慢第一条走 help 路径的用例。这不是 CLI 的
缺陷——真实 convert 调用是毫秒级。因此用 session 级 fixture 预热一次，
避免把环境开销摊到某个用例头上造成假超时。
"""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from md2html.cli import app

runner = CliRunner()
SAMPLE = Path(__file__).resolve().parent.parent / "examples" / "sample.md"


@pytest.fixture(scope="session", autouse=True)
def _warm_up_rich():
    """先付掉 rich 的首次导入成本，再跑用例。"""
    runner.invoke(app, ["--help"])
    runner.invoke(app, ["plugins"])


def test_help_smoke():
    res = runner.invoke(app, ["--help"])
    assert res.exit_code == 0
    assert "convert" in res.output
    assert "plugins" in res.output


def test_convert_help_no_longer_lists_removed_flags():
    """被裁剪的开关不得残留在 help 里，否则用户会照着失效文档传参。"""
    res = runner.invoke(app, ["convert", "--help"])
    assert res.exit_code == 0, res.output
    for flag in ("--no-gfm", "--callouts", "--no-callouts",
                 "--mermaid", "--no-mermaid", "--math", "--no-math",
                 "--assets", "--no-assets"):
        assert flag not in res.output, flag


def test_removed_flags_are_rejected():
    """传已删除的开关必须报错退出，而不是被静默忽略。"""
    for flag in ("--no-gfm", "--no-callouts", "--no-math", "--no-mermaid", "--no-assets"):
        res = runner.invoke(app, ["convert", str(SAMPLE), flag])
        assert res.exit_code != 0, f"{flag} 竟被接受"
        assert "No such option" in res.output or "no such option" in res.output.lower()


def test_version():
    res = runner.invoke(app, ["--version"])
    assert res.exit_code == 0
    assert res.output.strip().startswith("md2html ")


def test_plugins_lists_extensions():
    res = runner.invoke(app, ["plugins"])
    assert res.exit_code == 0
    assert "table" in res.output
    # 自研扩展也要列出来
    for name in ("callouts", "mermaid", "math"):
        assert name in res.output, name


def test_stdin_to_stdout():
    res = runner.invoke(app, ["convert", "-"], input="# 来自 stdin\n")
    assert res.exit_code == 0, res.output
    assert "<h1>来自 stdin</h1>" in res.output


def test_file_to_stdout():
    res = runner.invoke(app, ["convert", str(SAMPLE)])
    assert res.exit_code == 0, res.output
    assert "<h1>md2html 示例</h1>" in res.output
    assert "<table>" in res.output


def test_full_flag_wraps_document():
    res = runner.invoke(app, ["convert", str(SAMPLE), "--full", "--title", "演示"])
    assert res.exit_code == 0, res.output
    assert res.output.startswith("<!DOCTYPE html>")
    assert "<title>演示</title>" in res.output


def test_fragment_is_default():
    res = runner.invoke(app, ["convert", str(SAMPLE)])
    assert "<!DOCTYPE html>" not in res.output


def test_output_file_roundtrip(tmp_path: Path):
    out = tmp_path / "out.html"
    res = runner.invoke(app, ["convert", str(SAMPLE), "-o", str(out)])
    assert res.exit_code == 0, res.output
    assert out.exists()
    text = out.read_text(encoding="utf-8")
    assert "<h1>md2html 示例</h1>" in text
    assert "written:" in res.output


def test_missing_input_exits_with_code_2():
    res = runner.invoke(app, ["convert", "不存在的.md"])
    assert res.exit_code == 2
    assert "找不到输入文件" in res.output


def test_empty_directory_input_exits_zero_without_output(tmp_path: Path):
    """空目录不再被拒绝：目录模式正常走一遍，什么都不产出，退出 0。"""
    out = tmp_path / "out"
    res = runner.invoke(app, ["convert", str(tmp_path), "-o", str(out), "--no-progress"])
    assert res.exit_code == 0, res.output
    assert "nothing to convert" in res.output
    assert not out.exists()


def test_directory_input_is_dispatched_to_batch_mode(tmp_path: Path):
    """目录输入不再被拒绝：convert 自动分流到目录模式，-o 视作输出目录。"""
    src = tmp_path / "docs"
    src.mkdir()
    (src / "a.md").write_text("# A\n", encoding="utf-8")
    out = tmp_path / "outdir"
    res = runner.invoke(app, ["convert", str(src), "-o", str(out), "--no-progress"])
    assert res.exit_code == 0, res.output
    assert (out / "a.html").exists()
    assert "Traceback" not in res.output


def test_escape_html_flag():
    res = runner.invoke(app, ["convert", "-", "--escape-html"], input="<b>x</b>")
    assert res.exit_code == 0
    assert "&lt;b&gt;" in res.output


def test_hard_wrap_flag():
    res = runner.invoke(app, ["convert", "-", "--hard-wrap"], input="a\nb")
    assert res.exit_code == 0
    assert "<br" in res.output


def test_style_sheets_inlines_files(tmp_path):
    from typer.testing import CliRunner
    runner = CliRunner()
    a = tmp_path / "a.css"
    b = tmp_path / "b.css"
    a.write_text("body{color:red}", encoding="utf-8")
    b.write_text("body{color:blue}", encoding="utf-8")
    r = runner.invoke(
        app, ["convert", "--full", "--style-sheets", str(a), "--style-sheets", str(b), "-"],
        input="x",
    )
    assert r.exit_code == 0, r.output
    i, j = r.output.index("color:red"), r.output.index("color:blue")
    assert i < j  # 按传入顺序
    assert r.output.count("<style>") >= 2


def test_style_sheets_missing_file_fails():
    from typer.testing import CliRunner
    runner = CliRunner()
    r = runner.invoke(app, ["convert", "--full", "--style-sheets", "nope.css", "sample.md"])
    assert r.exit_code != 0
    assert "nope.css" in r.output
