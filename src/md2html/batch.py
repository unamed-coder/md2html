"""目录批量转换：把一个目录下的顶层 .md 非递归转成同名 .html。

与单文件模式（convert）的分工：convert 面向"一个输入、产物上 stdout 或
指定路径"，本模块面向"一批输入、产物落在另一个目录"。渲染本身完全复用
core.convert，这里只负责遍历、命名、写出与失败隔离。

设计取舍：
- 非递归。子目录不是"文件"，按跳过处理并记 DEBUG，不悄悄钻进去——
  用户说"目录下的 .md"时，递归与否的结果差异很大，宁可少做也不猜。
- 失败隔离。单个文件坏掉不影响同批其他文件，最后统一汇总；产物用
  "先写同目录临时文件、再 os.replace 改名"的方式落地，失败的文件在
  输出目录里不留任何痕迹，避免半截 HTML 被误当成功产物。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from . import core
from .logging import get_logger

log = get_logger("batch")

#: 认作 Markdown 源文件的后缀（小写比较）。
MD_SUFFIXES = frozenset({".md", ".markdown"})

#: 输出文件统一使用的后缀。
HTML_SUFFIX = ".html"


@dataclass(slots=True)
class BatchOutcome:
    """一批目录转换的结果。供 CLI 决定退出码与汇总措辞。"""

    succeeded: list[Path] = field(default_factory=list)
    failed: list[tuple[Path, str]] = field(default_factory=list)
    skipped_dirs: int = 0
    skipped_files: int = 0

    @property
    def total(self) -> int:
        return len(self.succeeded) + len(self.failed)

    @property
    def failed_count(self) -> int:
        return len(self.failed)


def is_markdown(path: Path) -> bool:
    """按后缀判断是否是 Markdown 源文件。"""
    return path.suffix.lower() in MD_SUFFIXES


def plan_targets(input_dir: Path, output_dir: Path) -> tuple[list[tuple[Path, Path]], int, int]:
    """列出本批要转换的 (源文件, 目标文件) 对，以及跳过的子目录/文件数。

    只用 sorted 遍历顶层，不做任何 IO 之外的副作用，方便测试单独校验命名。
    """
    pairs: list[tuple[Path, Path]] = []
    skipped_dirs = 0
    skipped_files = 0
    for entry in sorted(input_dir.iterdir(), key=lambda p: p.name):
        if entry.is_dir():
            skipped_dirs += 1
            log.debug("跳过子目录（非递归）: %s", entry)
            continue
        if not entry.is_file():
            # 符号链接指向不存在目标、FIFO、socket 等：不是可读取的常规文件
            skipped_files += 1
            log.debug("跳过非常规文件: %s", entry)
            continue
        if not is_markdown(entry):
            skipped_files += 1
            log.debug("跳过非 Markdown 文件: %s", entry)
            continue
        pairs.append((entry, output_dir / (entry.stem + HTML_SUFFIX)))
    return pairs, skipped_dirs, skipped_files


def _atomic_write_text(target: Path, text: str) -> None:
    """先写同目录 .part 临时文件再改名到位，避免留下半截产物。

    临时文件放目标同目录而不是系统 tempdir：os.replace 要求同一文件系统，
    跨设备会退化成复制+删除，中途失败反而更脏。
    """
    tmp = target.with_name(f".{target.name}.part")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, target)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def convert_directory(
    input_dir: Path,
    output_dir: Path,
    options: core.RenderOptions,
    *,
    progress=None,
) -> BatchOutcome:
    """把 input_dir 顶层的 .md 全部转成同名 .html 写进 output_dir。

    progress 传入一个有 .advance(task) / .update(task, **kw) 的进度对象时，
    会逐文件推进；为 None 则完全不产生进度输出（供测试与库调用）。

    单个文件失败只记录并继续，不抛出；目录本身不可用（不存在/不是目录/
    无法遍历）才抛 ValueError，由 CLI 转成退出码 2。
    """
    if not input_dir.exists():
        raise ValueError(f"输入目录不存在: {input_dir}")
    if not input_dir.is_dir():
        raise ValueError(f"输入不是目录: {input_dir}")

    outcome = BatchOutcome()
    pairs, outcome.skipped_dirs, outcome.skipped_files = plan_targets(input_dir, output_dir)

    if not pairs:
        # 先判空再建目录：空输入不该在磁盘上留下一个凭空出现的空目录，
        # CLI 的措辞也承诺了"输出目录未改动"。
        log.warning("目录里没有可转换的 Markdown 文件: %s", input_dir)
        return outcome

    output_dir.mkdir(parents=True, exist_ok=True)
    log.debug("输出目录就绪: %s", output_dir)

    task = progress.add_task("转换", total=len(pairs)) if progress is not None else None
    for src, dst in pairs:
        if progress is not None and task is not None:
            progress.update(task, description=f"转换 {src.name}")
        try:
            html = core.convert(src.read_text(encoding="utf-8"), options)
        except (OSError, UnicodeDecodeError) as exc:
            # 读取类失败：文件被挪走、权限不足、不是 UTF-8。归类为"这个文件
            # 没做成"，不中断整批。
            reason = f"{type(exc).__name__}: {exc}"
            outcome.failed.append((src, reason))
            log.warning("跳过（读取失败）%s: %s", src, reason)
        except Exception as exc:  # noqa: BLE001 —— 渲染插件不应拖垮整批
            reason = f"{type(exc).__name__}: {exc}"
            outcome.failed.append((src, reason))
            log.warning("跳过（转换失败）%s: %s", src, reason)
        else:
            try:
                _atomic_write_text(dst, html)
            except OSError as exc:
                reason = f"{type(exc).__name__}: {exc}"
                outcome.failed.append((src, reason))
                log.warning("跳过（写出失败）%s -> %s: %s", src, dst, reason)
            else:
                outcome.succeeded.append(dst)
                log.info("转换完成: %s -> %s（%d 字节）", src.name, dst.name, len(html.encode("utf-8")))
        if progress is not None and task is not None:
            progress.advance(task)

    return outcome
