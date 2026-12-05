"""日志层：标准库 logging 的薄封装。

分层约定
--------
* **stdout 是数据通道**——只出 HTML 产物。``md2html x.md > out.html``
  与 ``md2html a.md | head`` 必须继续可用，所以任何日志都不许碰 stdout。
* **stderr 是人的通道**——进度、摘要、诊断、错误全走这里。
* 真正的错误（输入不存在、样式表读不了）仍以 ``error: `` 前缀输出，
  且不受 ``--quiet`` 压制；退出码语义不变。

级别映射
--------
``--quiet``     WARNING  只留错误与告警
默认            INFO     每步一行：读取 / 转换 / 写出，附输入规模与耗时
``--verbose``   DEBUG    再加诊断：启用了哪些扩展、包了哪些资源

``--log-file`` 在以上之外另挂一个 FileHandler，固定 DEBUG 级并带时间戳，
用于事后排查；它不影响 stderr 上的详略。

为什么 core 里也拿 logger：core 不认识 CLI、不做 IO，但 logging 的记录
动作由 handler 决定去处，core 只是把事件交出去，不违反分层。
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

#: 包级 logger 名。所有模块挂在它的子命名空间下（md2html.core 等），
#: 这样一处配置即可统一控制，用户也能按 ``md2html`` 精确过滤。
ROOT_LOGGER_NAME = "md2html"

#: 进度行的级别。介于 INFO 与 WARNING 之间：比 INFO 醒目（是人要看的结果），
#: 但又不是错误。用 INFO+5=25，默认与 --verbose 下都会显示，--quiet 下隐藏。
PROGRESS = logging.INFO + 5
logging.addLevelName(PROGRESS, "PROGRESS")

# stderr 上错误行带大写级别名，与本项目既有的 "error: " 约定对齐；
# 其余级别只出裸消息，保持 CLI 干净。
_STDERR_FMT = "%(message)s"
_ERROR_FMT = "%(levelname)s: %(message)s"
_FILE_FMT = "%(asctime)s %(levelname)-8s %(name)s: %(message)s"

_CONFIGURED = False


class _LevelNameFormatter(logging.Formatter):
    """ERROR/WARNING 加级别前缀，INFO 与 PROGRESS 保持裸消息。"""

    def format(self, record: logging.LogRecord) -> str:
        if record.levelno >= logging.WARNING:
            self._style._fmt = _ERROR_FMT
        else:
            self._style._fmt = _STDERR_FMT
        return super().format(record)


class ProgressLogger(logging.LoggerAdapter):
    """给 logger 加一个 progress() 级别，并允许额外绑定上下文。

    用组合而非 ``setLoggerClass`` 子类化：后者只对调用之后**新建**的
    logger 生效，而模块导入期就已经建好了 md2html.cli / md2html.core
    这些实例，会拿到没有 progress() 的普通 Logger——直接 AttributeError。
    适配器包一层没有这个时序坑，也不动全局状态。
    """

    def progress(self, msg: str, *args, **kwargs) -> None:
        if self.logger.isEnabledFor(PROGRESS):
            self.log(PROGRESS, msg, *args, **kwargs)

    def process(self, msg, kwargs):
        # 让 %(message)s 之外的占位符也能用 extra 扩展，保持与原生一致
        return msg, kwargs


_ADAPTERS: dict[str, ProgressLogger] = {}


def get_logger(name: str) -> ProgressLogger:
    """取一个本包下的 logger。

    ``name`` 传 ``__name__`` 即可；会自动折进 ``md2html.*`` 命名空间，
    模块在包外被导入时也不会污染根 logger。返回的是带 progress() 的
    适配器，同一名字始终拿到同一实例。
    """
    if name == "__main__" or not name.startswith(ROOT_LOGGER_NAME):
        full = f"{ROOT_LOGGER_NAME}.{name}"
    else:
        full = name
    adapter = _ADAPTERS.get(full)
    if adapter is None:
        adapter = ProgressLogger(logging.getLogger(full), {})
        _ADAPTERS[full] = adapter
    return adapter


def setup_logging(
    *,
    verbose: bool = False,
    quiet: bool = False,
    log_file: str | Path | None = None,
    stream=None,
) -> logging.Logger:
    """配置日志层。进程内只装配一次，重复调用只调整级别。

    quiet 与 verbose 同时给出时以 quiet 为准（安静优先，脚本里更安全）。
    """
    global _CONFIGURED

    logger = logging.getLogger(ROOT_LOGGER_NAME)
    level = logging.WARNING if quiet else (logging.DEBUG if verbose else logging.INFO)

    # logger 本身常年放 DEBUG（最低），真正的详略门控放在各 handler 上。
    # 这样 stderr 与 --log-file 能各要各的级别：终端 INFO、文件 DEBUG 互不干扰。
    # 若把门控放在 logger 上，文件会被 stderr 的 INFO 挡住，一条 DEBUG 都收不到。
    logger.setLevel(logging.DEBUG)
    # 不向根 logger 冒泡：否则第三方库或基本配置会重复打印同一条
    logger.propagate = False

    if not _CONFIGURED:
        handler = logging.StreamHandler(stream if stream is not None else sys.stderr)
        handler.setFormatter(_LevelNameFormatter())
        logger.addHandler(handler)
        _CONFIGURED = True

    # 每次调用都刷新 stderr 的门：重复 setup（CLI 里 callback 与子命令各一次）
    # 时级别才不会粘住上一次的值
    for h in logger.handlers:
        if isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler):
            h.setLevel(level)

    if log_file:
        _attach_file_handler(logger, Path(log_file))

    return logger


def _attach_file_handler(logger: logging.Logger, path: Path) -> None:
    """挂文件 handler。失败只告警不中断——日志不该让转换失败。"""
    resolved = str(path)
    if any(getattr(h, "baseFilename", None) == resolved for h in logger.handlers):
        return  # 同一个文件已挂过，别重复写
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(path, encoding="utf-8")
    except OSError as exc:
        logger.warning("日志文件打不开 %s: %s，本次只写 stderr", path, exc.strerror)
        return
    handler.setFormatter(logging.Formatter(_FILE_FMT))
    handler.setLevel(logging.DEBUG)
    logger.addHandler(handler)
    logger.debug("日志文件已开启: %s", path)


def reset_logging() -> None:
    """拆掉本模块装上的 handler 并复位。仅供测试隔离使用。

    只摘自己那两个（StreamHandler / FileHandler），不 whole-sale clear——
    否则会把 pytest caplog 装的同名 handler 一起清掉，导致后续用例的
    日志捕获静默失效、看起来像"少了一条"。
    """
    global _CONFIGURED
    logger = logging.getLogger(ROOT_LOGGER_NAME)
    for h in list(logger.handlers):
        if isinstance(h, (logging.StreamHandler, logging.FileHandler)):
            logger.removeHandler(h)
            h.close()
    _ADAPTERS.clear()
    _CONFIGURED = False
