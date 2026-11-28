"""项目自定义异常。"""


class Md2HtmlError(Exception):
    """转换过程中的基类异常。"""


class InputFileError(Md2HtmlError):
    """输入文件不存在、不可读或不是文件。"""
