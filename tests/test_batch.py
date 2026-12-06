"""目录批量转换测试（走 convert 命令，按输入是目录自动分流）。

覆盖：命名一一对应、非递归、失败隔离、退出码、进度实现选择、原子写出。
沿用 test_logging.py 的隔离约定：日志关进临时目录，结束后复位 handler。
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from md2html import core
from md2html.batch import (
    HTML_SUFFIX,
    BatchOutcome,
    convert_directory,
    is_markdown,
    plan_targets,
)
from md2html.cli import app
from md2html.logging import reset_cli_logging
from md2html.progress import (
    LogProgress,
    NullProgress,
    ProgressLike,
    make_progress,
)

runner = CliRunner()


@pytest.fixture(autouse=True)
def _isolate(tmp_path_factory, monkeypatch):
    """日志目录必须放在 tmp_path 之外。

    一开始放在 tmp_path/"logs"，结果它自己被 plan_targets 当成子目录统计，
    把"1 个子目录"变成"2 个"——测试隔离目录污染了被测目录。
    """
    logdir = tmp_path_factory.mktemp("md2html-logs")
    monkeypatch.setenv("MD2HTML_LOG_DIR", str(logdir))
    yield
    reset_cli_logging()


@pytest.fixture
def tree(tmp_path) -> Path:
    """造一个含子目录、非 md、坏文件的输入目录。"""
    (tmp_path / "a.md").write_text("# A\n\nhello\n", encoding="utf-8")
    (tmp_path / "b.markdown").write_text("# B\n", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("not markdown\n", encoding="utf-8")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "c.md").write_text("# C\n", encoding="utf-8")
    (tmp_path / "bad.md").write_bytes(b"\xff\xfe invalid")
    return tmp_path


OPTS = core.RenderOptions()


# ---------- 纯函数层：后缀判定与命名规划 ----------


@pytest.mark.parametrize(
    "name,expected",
    [("a.md", True), ("a.MD", True), ("a.markdown", True), ("a.md.bak", False),
     ("a.txt", False), ("a", False), ("a.html", False)],
)
def test_is_markdown(name, expected):
    assert is_markdown(Path(name)) is expected


def test_plan_targets_maps_stem_to_html(tmp_path):
    (tmp_path / "hello world.md").write_text("# x\n", encoding="utf-8")
    (tmp_path / "skip.txt").write_text("x", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    pairs, skipped_dirs, skipped_files = plan_targets(tmp_path, tmp_path / "out")
    assert pairs == [(tmp_path / "hello world.md", tmp_path / "out" / "hello world.html")]
    assert skipped_dirs == 1 and skipped_files == 1


def test_plan_targets_is_sorted(tmp_path):
    for n in ("b.md", "a.md", "c.md"):
        (tmp_path / n).write_text("# x\n", encoding="utf-8")
    pairs, _, _ = plan_targets(tmp_path, tmp_path / "out")
    assert [p.name for p, _ in pairs] == ["a.md", "b.md", "c.md"]


# ---------- 批量转换核心 ----------


def test_convert_directory_names_match_one_to_one(tree, tmp_path):
    out = tmp_path / "out"
    outcome = convert_directory(tree, out, OPTS, progress=NullProgress())
    # 只有 a.md / b.markdown 可转；bad.md 读取失败
    assert {p.stem for p in out.glob("*" + HTML_SUFFIX)} == {"a", "b"}
    assert [p.name for p in outcome.succeeded] == ["a.html", "b.html"]
    assert len(outcome.failed) == 1 and outcome.failed[0][0].name == "bad.md"


def test_convert_directory_is_not_recursive(tree, tmp_path):
    out = tmp_path / "out"
    convert_directory(tree, out, OPTS, progress=NullProgress())
    assert not (out / "c.html").exists()
    assert sorted(p.name for p in out.iterdir()) == ["a.html", "b.html"]


def test_failed_file_leaves_no_artifact(tree, tmp_path):
    """失败即无产物：不能留下半截 .html，也不能留 .part 临时文件。"""
    out = tmp_path / "out"
    convert_directory(tree, out, OPTS, progress=NullProgress())
    assert not (out / "bad.html").exists()
    assert [p for p in out.iterdir() if p.suffix == ".part"] == []
    assert list(out.glob(".*.part")) == []


def test_html_content_is_real(tree, tmp_path):
    out = tmp_path / "out"
    convert_directory(tree, out, OPTS, progress=NullProgress())
    text = (out / "a.html").read_text(encoding="utf-8")
    assert "hello" in text
    # 与单文件模式产物完全一致：复用同一个 core.convert
    assert text == core.convert("# A\n\nhello\n", OPTS)


def test_empty_dir_reports_nothing(tmp_path):
    out = tmp_path / "out"
    outcome = convert_directory(tmp_path, out, OPTS, progress=NullProgress())
    assert outcome.total == 0
    assert outcome.succeeded == [] and outcome.failed == []


def test_missing_input_dir_raises(tmp_path):
    with pytest.raises(ValueError, match="不存在"):
        convert_directory(tmp_path / "nope", tmp_path / "out", OPTS)


def test_input_file_not_dir_raises(tmp_path):
    f = tmp_path / "f.md"
    f.write_text("# x\n", encoding="utf-8")
    with pytest.raises(ValueError, match="不是目录"):
        convert_directory(f, tmp_path / "out", OPTS)


def test_existing_files_in_output_are_kept(tree, tmp_path):
    """输出目录里已有的旧文件不清理——目录导出只增不删。"""
    out = tmp_path / "out"
    out.mkdir()
    (out / "stale.html").write_text("old", encoding="utf-8")
    convert_directory(tree, out, OPTS, progress=NullProgress())
    assert (out / "stale.html").read_text(encoding="utf-8") == "old"


def test_progress_callback_receives_all_files(tree, tmp_path):
    """进度对象应每个文件都被 advance 一次，无论成败。"""
    calls: list[str] = []

    class Spy(ProgressLike):
        def add_task(self, description, total=None):
            calls.append(f"add:{total}")
            return 0

        def update(self, task, **kwargs):
            calls.append("update")

        def advance(self, task, step=1):
            calls.append("advance")

        def close(self):
            calls.append("close")

    convert_directory(tree, tmp_path / "out", OPTS, progress=Spy())
    assert calls[0] == "add:3"  # a.md, b.markdown, bad.md
    assert calls.count("advance") == 3
    # batch 不 close 进度对象（它没创建，不该替别人收尾）；由 CLI 负责
    assert "close" not in calls


def test_dangling_symlink_is_skipped_not_failed(tree, tmp_path):
    """悬空符号链接计入 skipped_files，不算失败，也不影响同批其他文件。

    is_file() 对悬空链接返回 False，所以它走"非常规文件"分支被跳过。
    这是有意的：链接目标不存在属于目录内容问题，不是转换故障。
    """
    (tmp_path / "gone.md").symlink_to(tmp_path / "does-not-exist")
    out = tmp_path / "out"
    outcome = convert_directory(tmp_path, out, OPTS, progress=NullProgress())
    assert {p.name for p in outcome.succeeded} == {"a.html", "b.html"}
    assert [src.name for src, _ in outcome.failed] == ["bad.md"]
    assert outcome.skipped_files == 2  # notes.txt + 悬空链接
    assert not (out / "gone.html").exists()


# ---------- 进度实现选择 ----------


def test_make_progress_disabled_is_null():
    assert isinstance(make_progress(enabled=False), NullProgress)


def test_make_progress_non_tty_is_log(monkeypatch):
    monkeypatch.setattr("md2html.progress.sys.stderr.isatty", lambda: False)
    p = make_progress(enabled=True)
    assert isinstance(p, LogProgress)
    p.close()  # 不抛、且卸掉 handler


def test_rich_progress_actually_renders(monkeypatch):
    """回归：RichProgress 必须真的渲染出进度。

    曾经漏掉 start() —— rich 未 start 时 advance() 只改内部计数、不渲染，
    表现是"进度条完全不出现且无任何报错"。只断言 isinstance 抓不到，
    所以这里捕获真实 Console 的写入内容来断言。
    """
    import io

    from rich.console import Console as RealConsole

    from md2html.progress import RichProgress

    monkeypatch.setattr("md2html.progress.sys.stderr.isatty", lambda: True)
    buf = io.StringIO()
    holder: dict[str, RealConsole] = {}

    def _make_console(*a, **kw):
        kw["file"] = buf
        c = RealConsole(*a, **kw)
        holder["c"] = c
        return c

    monkeypatch.setattr("md2html.progress.Console", _make_console)
    p = RichProgress()
    assert p.colored is True
    assert p._inner.live.is_started is False, "add_task 之前不应启动"
    t = p.add_task("转换", total=3)
    assert p._inner.live.is_started, "Progress 未 start()，进度条不会渲染"
    for _ in range(3):
        p.update(t, description="转换 a.md")
        p.advance(t)
    p.close()
    assert not p._inner.live.is_started, "close() 后应已停止"
    text = buf.getvalue()
    assert "转换" in text
    assert "3/3" in text, f"未见 3/3 计数：{text!r}"
    assert "\x1b[" in text, f"未见 ANSI 序列（进度条未渲染）：{text!r}"


def test_rich_progress_close_is_idempotent(monkeypatch):
    """close() 调两次不能抛（异常路径上可能重复 close）。"""
    import io

    from md2html.progress import RichProgress

    monkeypatch.setattr("md2html.progress.Console", lambda *a, **kw: __import__("rich").console.Console(*a, file=io.StringIO(), **{k: v for k, v in kw.items() if k != "stderr"}))
    p = RichProgress()
    p.add_task("转换", total=1)
    p.close()
    p.close()  # 不抛即通过


def test_make_progress_color_choice(monkeypatch, tmp_path):
    """颜色选择：NO_COLOR 最高优先降级；rich 判不出颜色时补 standard。"""
    import io

    from rich.console import Console as RealConsole

    import md2html.progress as P

    monkeypatch.setattr(P.sys.stderr, "isatty", lambda: True)
    seen: list[RealConsole | None] = []

    def _make(*a, **kw):
        kw.pop("stderr", None)
        c = RealConsole(*a, file=io.StringIO(), **kw)
        seen.append(c)
        return c

    monkeypatch.setattr(P, "Console", _make)

    monkeypatch.setenv("NO_COLOR", "1")
    assert isinstance(P.make_progress(enabled=True), P.LogProgress)
    assert seen and seen[-1].color_system is None, "NO_COLOR 下不应开启颜色"

    monkeypatch.delenv("NO_COLOR", raising=False)
    res = P.make_progress(enabled=True)
    assert isinstance(res, P.RichProgress)
    assert seen[-1].color_system is not None, "TERM=dumb 且无 NO_COLOR 时应补颜色"
    res.close()


def test_log_progress_survives_warning_level(capsys, monkeypatch):
    """降级进度行必须可见：控制台默认 WARNING 也不许把它静音。"""
    monkeypatch.setattr("md2html.progress.sys.stderr.isatty", lambda: False)
    p = make_progress(enabled=True)
    t = p.add_task("转换", total=2)
    p.advance(t)
    p.advance(t)
    p.close()
    err = capsys.readouterr().err
    assert "开始批量转换：共 2 个文件" in err
    assert "进度 1/2" in err and "进度 2/2" in err


def test_log_progress_close_removes_handler(monkeypatch):
    """close 后 handler 必须卸干净，避免后续输出重复或写进已关闭的流。"""
    import logging

    monkeypatch.setattr("md2html.progress.sys.stderr.isatty", lambda: False)
    name = "md2html.progress"
    before = len(logging.getLogger(name).handlers)
    p = make_progress(enabled=True)
    assert len(logging.getLogger(name).handlers) == before + 1
    p.close()
    assert len(logging.getLogger(name).handlers) == before


# ---------- CLI 层：退出码与汇总 ----------


def test_cli_success_exit_zero(tmp_path):
    """目录里全是好文件时退出码 0。"""
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.md").write_text("# A\n", encoding="utf-8")
    (src / "b.md").write_text("# B\n", encoding="utf-8")
    res = runner.invoke(app, ["convert", str(src), "-o", str(tmp_path / "out"), "--no-progress"])
    assert res.exit_code == 0, res.output
    assert "written: 2 个文件" in res.output
    assert "全部 2 个文件转换成功" in res.output
    assert "skipped" not in res.output  # 没有跳过项就不该提这一行


def test_cli_failure_exit_one(tree, tmp_path):
    """有文件失败必须退出 1——CI 靠这个感知批次失败，不能静默退 0。"""
    res = runner.invoke(app, ["convert", str(tree), "-o", str(tmp_path / "out"), "--no-progress"])
    assert res.exit_code == 1
    assert "failed: bad.md" in res.output
    assert "成功 2，失败 1" in res.output


def test_cli_reports_skips(tree, tmp_path):
    res = runner.invoke(app, ["convert", str(tree), "-o", str(tmp_path / "out"), "--no-progress"])
    assert "1 个子目录（非递归）" in res.output
    assert "1 个非 .md 文件" in res.output


def test_cli_empty_dir_exit_zero_and_no_output_dir(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    out = tmp_path / "out"
    res = runner.invoke(app, ["convert", str(empty), "-o", str(out), "--no-progress"])
    assert res.exit_code == 0, res.output
    assert "nothing to convert" in res.output
    assert not out.exists()


def test_cli_missing_input_exits_two(tmp_path):
    res = runner.invoke(app, ["convert", str(tmp_path / "nope"), "-o", str(tmp_path / "out")])
    assert res.exit_code == 2


def test_cli_creates_output_dir_recursively(tree, tmp_path):
    out = tmp_path / "deep" / "nested" / "out"
    res = runner.invoke(app, ["convert", str(tree), "-o", str(out), "--no-progress"])
    assert res.exit_code == 1  # 有坏文件；但目录应已建好并产出好文件
    assert (out / "a.html").exists()


def test_cli_full_flag_propagates(tree, tmp_path):
    """目录模式必须把 --full 传给渲染，否则与单文件模式不一致。"""
    out = tmp_path / "out"
    res = runner.invoke(
        app, ["convert", str(tree), "-o", str(out), "--full", "--no-progress"]
    )
    assert res.exit_code == 1  # bad.md 预期失败；好文件仍须按 --full 渲染
    text = (out / "a.html").read_text(encoding="utf-8")
    assert "<!DOCTYPE html>" in text
    assert text == core.convert("# A\n\nhello\n", core.RenderOptions(full_document=True))


def test_cli_help_has_no_separate_dir_command():
    """目录能力必须并进 convert，不新增子命令。"""
    res = runner.invoke(app, ["--help"])
    assert res.exit_code == 0
    assert "convert" in res.output
    assert "convert-dir" not in res.output


def test_cli_dispatches_file_vs_dir_by_input(tmp_path):
    """同一条 convert 命令：输入是文件走单文件模式，是目录走批量模式。"""
    src = tmp_path / "docs"
    src.mkdir()
    (src / "a.md").write_text("# A\n", encoding="utf-8")

    as_file = runner.invoke(app, ["convert", str(src / "a.md"), "-o", str(tmp_path / "single.html")])
    assert as_file.exit_code == 0, as_file.output
    assert "written:" in as_file.output
    assert (tmp_path / "single.html").exists()

    as_dir = runner.invoke(app, ["convert", str(src), "-o", str(tmp_path / "outdir"), "--no-progress"])
    assert as_dir.exit_code == 0, as_dir.output
    assert "written: 1 个文件" in as_dir.output
    assert (tmp_path / "outdir" / "a.html").exists()


def test_cli_dir_mode_defaults_output_to_input_dir(tmp_path):
    """目录模式省略 -o 时写回输入目录本身。"""
    src = tmp_path / "docs"
    src.mkdir()
    (src / "a.md").write_text("# A\n", encoding="utf-8")
    res = runner.invoke(app, ["convert", str(src), "--no-progress"])
    assert res.exit_code == 0, res.output
    assert (src / "a.html").exists()


def test_cli_dir_mode_progress_is_off_by_flag(tmp_path):
    """--no-progress 下不出现进度控制字符，只有汇总行。"""
    src = tmp_path / "docs"
    src.mkdir()
    (src / "a.md").write_text("# A\n", encoding="utf-8")
    res = runner.invoke(app, ["convert", str(src), "-o", str(tmp_path / "o"), "--no-progress"])
    assert "\r" not in res.output
    assert "全部 1 个文件转换成功" in res.output


def test_convert_single_non_utf8_exits_two_cleanly(tmp_path):
    """回归：非 UTF-8 单文件不得抛 traceback，应与"文件不存在"同为退出码 2。"""
    bad = tmp_path / "bad.md"
    bad.write_bytes(b"\xff\xfe")
    res = runner.invoke(app, ["convert", str(bad), "-o", str(tmp_path / "o.html")])
    assert res.exit_code == 2
    assert "Traceback" not in res.output
    assert "不是合法 UTF-8" in res.output


def test_outcome_helpers():
    o = BatchOutcome(succeeded=[Path("a.html")], failed=[(Path("b.md"), "reason")])
    assert o.total == 2 and o.failed_count == 1
    assert BatchOutcome().total == 0
