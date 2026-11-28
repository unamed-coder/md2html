"""cli 模块的单元测试。"""

import pytest

from md2html.cli import build_parser, main


def test_parser_requires_input():
    with pytest.raises(SystemExit):
        build_parser().parse_args([])


def test_parser_defaults(tmp_path):
    args = build_parser().parse_args(["doc.md"])
    assert args.input.name == "doc.md"
    assert args.output is None


def test_parser_output_flag(tmp_path):
    args = build_parser().parse_args(["doc.md", "-o", "out.html"])
    assert args.output.name == "out.html"


def test_main_success(tmp_path, capsys):
    src = tmp_path / "a.md"
    src.write_text("# Hi", encoding="utf-8")
    rc = main([str(src)])
    assert rc == 0
    assert (tmp_path / "a.html").exists()
    assert "已生成" in capsys.readouterr().out


def test_main_missing_file_returns_1(tmp_path, capsys):
    rc = main([str(tmp_path / "ghost.md")])
    assert rc == 1
    assert "错误" in capsys.readouterr().err
