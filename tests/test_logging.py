"""日志层测试：级别分流、stderr/stdout 隔离、--log-file。

关键 invariant：**stdout 永远只有产物**。日志再怎么开也不许污染它，
否则 ``md2html x.md > out.html`` 与管道用法就废了。下面多条用例都在守这条。
"""

from __future__ import annotations

import logging
from pathlib import Path

import pytest
from typer.testing import CliRunner

from md2html.cli import app
from md2html.logging import (
    PROGRESS,
    get_logger,
    reset_logging,
    setup_logging,
)

# typer 0.26+ 内置（vendored）click，CliRunner 默认就把 stdout/stderr 分开捕获，
# 没有 mix_stderr 参数；res.stdout 与 res.stderr 可分别断言。
runner = CliRunner()
SAMPLE = Path(__file__).resolve().parent.parent / "examples" / "sample.md"


class _Patch:
    """极简 monkeypatch：替换属性并在用例结束后还原。"""

    def __init__(self):
        self._undo = []

    def __call__(self, obj, name, value):
        self._undo.append((obj, name, getattr(obj, name)))
        setattr(obj, name, value)

    def undo(self):
        for obj, name, old in reversed(self._undo):
            setattr(obj, name, old)


_MP = _Patch()
monkeypatch_read = _MP


@pytest.fixture(autouse=True)
def _undo_patch():
    yield
    _MP.undo()


@pytest.fixture(autouse=True)
def _isolate_logging():
    """每个用例前后复位 handler，避免串台与文件句柄泄漏。"""
    reset_logging()
    yield
    reset_logging()


def _run(args: list[str], inp: str | None = None):
    return runner.invoke(app, args, input=inp)


# --- 基础配置 ------------------------------------------------------------


def _stderr_handler():
    for h in logging.getLogger("md2html").handlers:
        if isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler):
            return h
    raise AssertionError("stderr handler 没装上")


def test_default_level_is_info():
    """门控在 handler 上：logger 常年 DEBUG，stderr 默认 INFO。"""
    setup_logging()
    assert _stderr_handler().level == logging.INFO


def test_quiet_wins_over_verbose():
    """安静优先：脚本里同时传 -q -v 时不该被吵到。"""
    setup_logging(verbose=True, quiet=True)
    assert _stderr_handler().level == logging.WARNING


def test_verbose_enables_debug():
    setup_logging(verbose=True)
    assert _stderr_handler().level == logging.DEBUG


def test_setup_twice_does_not_stick_to_old_level():
    """重复 setup 级别不能粘住上一次的值。"""
    setup_logging(verbose=True)
    setup_logging(quiet=True)
    assert _stderr_handler().level == logging.WARNING


def test_logger_namespaced_under_package():
    assert get_logger("md2html.core").name == "md2html.core"
    # 包外模块名也被折进来，避免污染根 logger
    assert get_logger("some.module").name == "md2html.some.module"


def test_no_propagation_to_root():
    """冒泡会让第三方或 basicConfig 重复打印同一条。"""
    logger = setup_logging()
    assert logger.propagate is False


def test_progress_level_between_info_and_warning():
    assert logging.INFO < PROGRESS < logging.WARNING
    assert logging.getLevelName(PROGRESS) == "PROGRESS"


def test_progress_reaches_stderr_by_default():
    """CLI 走真子进程式调用来验证进度行；这里直接验适配器不抛异常。

    不混用 caplog：它的 handler 有独立级别，会干扰对 stderr 的断言。
    """
    res = _run(["convert", str(SAMPLE)])
    assert res.exit_code == 0, res.stderr
    assert "转换完成" in res.stderr


def test_progress_hidden_when_quiet():
    res = _run(["convert", str(SAMPLE), "-q"])
    assert res.exit_code == 0, res.stderr
    assert "转换完成" not in res.stderr


def test_reconfigure_does_not_duplicate_handlers():
    """重复 setup 不该堆出多条 stderr（否则每条日志打印三遍）。

    只统计本模块自己装的 handler：pytest 的 caplog 也会挂同名 handler，
    数总数会受测试框架干扰。
    """
    setup_logging()
    setup_logging(verbose=True)
    setup_logging(quiet=True)
    # 只认 setup_logging 自己装的那个 stderr handler。caplog 挂的
    # LogCaptureHandler 是 StreamHandler 子类且同名，得按模块排除掉。
    mine = [
        h
        for h in logging.getLogger("md2html").handlers
        if type(h).__module__.startswith("logging")
        and isinstance(h, logging.StreamHandler)
        and not isinstance(h, logging.FileHandler)
    ]
    assert len(mine) == 1, [type(h).__name__ for h in mine]


# --- CLI 行为 ------------------------------------------------------------


def test_stdout_stays_clean_html():
    """产物可重定向：stdout 里除了 HTML 什么都没有。"""
    res = _run(["convert", str(SAMPLE)])
    assert res.exit_code == 0, res.stderr
    assert res.stdout.lstrip().startswith("<") or res.stdout  # 有产物
    assert "转换完成" not in res.stdout
    assert "读取" not in res.stdout


def test_default_logs_go_to_stderr():
    res = _run(["convert", str(SAMPLE), "-o", str(SAMPLE.parent / "x.html")])
    assert res.exit_code == 0, res.stderr
    assert "written:" in res.stderr
    assert "written:" not in res.stdout


def test_quiet_suppresses_progress_but_keeps_errors():
    res = _run(["convert", "不存在的文件.md", "-q"])
    assert res.exit_code == 2
    # error 不被 -q 压掉，且带级别前缀（沿用本项目原有的 error: 约定）
    assert "ERROR: 找不到输入文件" in res.stderr


def test_verbose_shows_diagnostic_details():
    res = _run(["convert", str(SAMPLE), "-v"])
    assert res.exit_code == 0, res.stderr
    assert "扩展：" in res.stderr
    assert "选项：" in res.stderr
    assert "解析完成" in res.stderr


def test_default_hides_diagnostic_details():
    res = _run(["convert", str(SAMPLE)])
    assert "扩展：" not in res.stderr
    assert "解析完成" not in res.stderr


def test_stdin_logs_source():
    """- 读 stdin；不传 -o 时产物直接进 stdout，日志走 stderr。"""
    res = _run(["convert", "-"], inp="# 你好")
    assert res.exit_code == 0, res.stderr
    assert "从 stdin 读取" in res.stderr
    assert "<h1>你好</h1>" in res.stdout
    assert "从 stdin 读取" not in res.stdout


def test_stale_input_reports_error():
    """非普通文件要走日志层的 error 行，而不是抛 traceback。"""
    res = _run(["convert", "/dev/null"])
    assert res.exit_code == 2
    assert "ERROR: /dev/null 不是普通文件" in res.stderr

def test_undecodable_input_reports_error(tmp_path: Path):
    """解码失败同样收进日志层，退出码 2。"""
    bad = tmp_path / "bad.md"
    bad.write_bytes(b"\xff\xfe not utf-8")
    res = _run(["convert", str(bad)])
    assert res.exit_code == 2
    assert "ERROR:" in res.stderr
    assert "UTF-8" in res.stderr


# --- --log-file ----------------------------------------------------------


def test_log_file_gets_debug_detail(tmp_path: Path):
    """--log-file 里固定留 DEBUG 明细，即使 stderr 上是默认 INFO。"""
    out = tmp_path / "run.log"
    res = _run(["convert", str(SAMPLE), "--log-file", str(out)])
    assert res.exit_code == 0, res.stderr
    text = out.read_text(encoding="utf-8")
    assert "扩展：" in text
    assert "选项：" in text
    assert "解析完成" in text
    # 文件行带时间戳 + 级别 + logger 名，stderr 行只有裸消息
    lines = text.splitlines()
    info_line = next(ln for ln in lines if "读取" in ln)
    parts = info_line.split()
    # 格式：日期 时间 级别 logger名: 消息
    assert parts[2] == "INFO" and parts[3].startswith("md2html")
    assert any(ln.split()[2] == "DEBUG" for ln in lines)

def test_log_file_stderr_stays_concise(tmp_path: Path):
    """开了 --log-file 不该顺带把 stderr 也变吵——文件详、终端简。"""
    out = tmp_path / "run.log"
    res = _run(["convert", str(SAMPLE), "--log-file", str(out), "-o", str(out.parent / "o.html")])
    assert res.exit_code == 0, res.stderr
    assert "扩展：" not in res.stderr
    assert "written:" in res.stderr
    assert "解析完成" not in res.stderr


def test_log_file_creates_parent_dirs(tmp_path: Path):
    out = tmp_path / "deep" / "nested" / "run.log"
    res = _run(["convert", str(SAMPLE), "--log-file", str(out)])
    assert res.exit_code == 0, res.stderr
    assert out.exists()


def test_quiet_does_not_affect_log_file(tmp_path: Path):
    """-q 压 stderr；文件仍留全量 DEBUG，便于事后排查。

    这是最有用的组合：终端安静，细节落盘。
    """
    out = tmp_path / "run.log"
    res = _run(["convert", str(SAMPLE), "-q", "--log-file", str(out)])
    assert res.exit_code == 0, res.stderr
    text = out.read_text(encoding="utf-8")
    assert "扩展：" in text
    assert "解析完成" in text
    assert res.stderr == ""


def test_broken_log_file_path_warns_but_converts(tmp_path: Path):
    """日志写不了不该让转换失败——只告警。"""
    blocker = tmp_path / "afile"
    blocker.write_text("x", encoding="utf-8")
    target = blocker / "nested" / "run.log"  # 父路径是普通文件，必失败
    res = _run(["convert", str(SAMPLE), "--log-file", str(target)])
    assert res.exit_code == 0, res.stderr
    assert "WARNING: 日志文件打不开" in res.stderr
    assert "<" in res.stdout


def test_plugins_command_accepts_log_flags():
    res = _run(["plugins", "-v"])
    assert res.exit_code == 0, res.stderr
    assert "列出插件清单" in res.stderr
    assert "[extension]" in res.stdout


def test_unreadable_style_sheet_logs_error(tmp_path: Path, caplog):
    """样式表存在但 read_text 失败时，走日志层 error 并 SystemExit(2)。

    不走 CLI：typer 的 exists=True / dir_okay=False 会先拦掉大部分畸形输入
    （那也是退出码 2，行为正确，见下一个用例）。这里覆盖它拦不住的
    「路径合法但读失败」这一档，所以直接调内部函数。
    capsys 抓不到——stderr handler 在导入期就已建好，捕获启动晚于它。
    """
    from md2html.assets import _inline_sheet

    sheet = tmp_path / "x.css"
    sheet.write_text("body{}", encoding="utf-8")
    real = Path.read_text

    def boom(self, *a, **k):
        if self == sheet:
            raise OSError(13, "Permission denied")
        return real(self, *a, **k)

    monkeypatch_read(Path, "read_text", boom)
    with caplog.at_level(logging.ERROR, logger="md2html"), pytest.raises(SystemExit) as exc:
        _inline_sheet(sheet)
    assert exc.value.code == 2
    assert any(
        r.levelno == logging.ERROR and "样式表读不了" in r.message and "Permission denied" in r.message
        for r in caplog.records
    )


def test_style_sheet_cli_rejects_missing(tmp_path: Path):
    """CLI 层：不存在 / 是目录的样式表由 typer 拦下，退出码同样是 2。"""
    sheet = tmp_path / "adir"
    sheet.mkdir()
    res = _run(
        ["convert", str(SAMPLE), "--full", "--style-sheets", str(sheet), "-o", str(tmp_path / "o.html")]
    )
    assert res.exit_code == 2
    assert "Invalid value" in res.stderr


def test_style_fallback_warns_but_succeeds(tmp_path: Path):
    """--style 给的名字找不到时：warning + 仍成功，产物里留 <link>。"""
    out = tmp_path / "o.html"
    res = _run(["convert", str(SAMPLE), "--full", "--style", "查无此主题", "-o", str(out)])
    assert res.exit_code == 0, res.stderr
    assert "WARNING: --style 查无此主题" in res.stderr
    assert 'href="查无此主题"' in out.read_text(encoding="utf-8")
