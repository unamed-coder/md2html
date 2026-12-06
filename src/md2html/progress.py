"""进度条：目录批量转换时给用户一个"跑到哪了"的直观反馈。

为什么不用 rich.progress.track：它是个一次性遍历包装，拿不到"当前处理
哪个文件"这种细粒度更新，也不好和日志交错。这里自己持有 Progress 实例，
逐文件 update(description=...) + advance(...)。

关键取舍——**进度条只走 stderr，且非 TTY 时自动降级为逐行日志**：
- 走 stderr 是为了不污染数据通道，与"日志一律 stderr"的既有约定一致；
- 非 TTY（重定向到文件、CI、被父进程管道读取）时刷屏式刷新会产生海量
  无意义控制字符，这时改成每个文件打一行 INFO，反而更好用。
"""

from __future__ import annotations

import logging
import sys
from typing import Protocol

from rich.console import Console
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TaskID,
    TextColumn,
    TimeElapsedColumn,
)

from .logging import get_logger

log = get_logger("progress")


class ProgressLike(Protocol):
    """batch 模块依赖的最小进度接口，便于测试传入假对象。"""

    def add_task(self, description: str, total: int | None = None) -> TaskID: ...

    def update(self, task: TaskID, **kwargs) -> None: ...

    def advance(self, task: TaskID, step: int = 1) -> None: ...

    def close(self) -> None: ...


class NullProgress:
    """空实现：调用方不想要进度输出时用（测试、库调用）。"""

    def add_task(self, description: str, total: int | None = None) -> TaskID:  # noqa: D102
        return TaskID(0)

    def update(self, task: TaskID, **kwargs) -> None:  # noqa: D102
        return None

    def advance(self, task: TaskID, step: int = 1) -> None:  # noqa: D102
        return None

    def close(self) -> None:  # noqa: D102
        return None


class ProgressHandler(logging.StreamHandler):
    """进度行的专用 handler：只要没被 --quiet 关掉，就一定显示。

    为什么不能用 log.info：控制台默认级别是 WARNING（见 logging 层），
    普通 INFO 在非 TTY 下降级会被静默丢弃，用户看到"什么都没发生"。
    进度是给用户看的反馈、不是诊断信息，不该受级别门控——所以它自己
    挂一个 INFO 级 handler，只处理 md2html.progress 这一个 logger，
    不影响其他模块的级别设置。
    """

    def __init__(self, stream) -> None:
        super().__init__(stream)
        self.setLevel(logging.INFO)
        self.setFormatter(logging.Formatter("%(message)s"))


class LogProgress:
    """非 TTY 降级实现：不画条，只在推进时打一行。"""

    def __init__(self, total: int = 0) -> None:
        self._total = total
        self._done = 0
        self._handler: ProgressHandler | None = None
        self._install()

    def _install(self) -> None:
        """挂上专用 handler，并把 logger 设为 INFO 且不再向上传播。

        propagate=False 是关键：否则这行会被根 logger 的控制台 handler
        再打一遍，用户看到重复输出。
        """
        logger = logging.getLogger("md2html.progress")
        handler = ProgressHandler(sys.stderr)
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
        self._handler = handler

    def close(self) -> None:
        """卸掉 handler。不卸的话后续命令的进度会往已关闭的流里写。"""
        if self._handler is not None:
            logging.getLogger("md2html.progress").removeHandler(self._handler)
            self._handler = None

    def add_task(self, description: str, total: int | None = None) -> TaskID:
        if total is not None:
            self._total = total
        log.info("开始批量转换：共 %d 个文件", self._total)
        return TaskID(0)

    def update(self, task: TaskID, **kwargs) -> None:  # noqa: D102
        return None

    def advance(self, task: TaskID, step: int = 1) -> None:  # noqa: D102
        self._done += step
        log.info("进度 %d/%d", self._done, self._total)


class RichProgress:
    """rich 进度条的薄适配器：只为补上一个 close()。

    rich.progress.Progress 没有 close()，跑完需要调用方自己 stop()，否则
    spinners 线程会一直挂着、解释器退出时可能往已关闭的 stderr 写。
    用适配器把 stop() 收进 close()，调用方就只需认一个接口。
    """

    def __init__(self) -> None:
        # 显式指定 Console(stderr=True)：rich 默认 Console 流向 stdout，若不
        # 指定，进度条会混进 HTML 产物。这是"日志/进度一律 stderr"的落点。
        self._inner = Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            MofNCompleteColumn(),
            TimeElapsedColumn(),
            console=Console(stderr=True),
            transient=False,
        )

    def add_task(self, description: str, total: int | None = None) -> TaskID:  # noqa: D102
        return self._inner.add_task(description, total=total)

    def update(self, task: TaskID, **kwargs) -> None:  # noqa: D102
        self._inner.update(task, **kwargs)

    def advance(self, task: TaskID, step: int = 1) -> None:  # noqa: D102
        self._inner.advance(task, step)

    def close(self) -> None:  # noqa: D102
        self._inner.stop()


def make_progress(enabled: bool) -> ProgressLike:
    """按环境选择进度实现。

    enabled=False（--no-progress 或 --quiet）时完全静默；
    stderr 不是终端时用 LogProgress；否则用 rich 进度条。
    """
    if not enabled:
        return NullProgress()
    if not sys.stderr.isatty():
        return LogProgress()
    return RichProgress()
