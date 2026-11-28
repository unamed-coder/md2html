# md2html 示例文档

这是一个用来验证转换效果的 **Markdown** 示例，涵盖常用语法。

## 文本样式

支持 *斜体*、**粗体**、`行内代码`，以及 [链接](https://example.com)。

## 列表

- 第一项
- 第二项
  1. 有序子项 A
  2. 有序子项 B

## 代码块

```python
def greet(name: str) -> str:
    return f"Hello, {name}!"

print(greet("world"))
```

## 表格

| 语法 | 说明 | 支持 |
| --- | --- | --- |
| 标题 | `#` | ✅ |
| 表格 | `\|` | ✅ |
| 代码 | ```` ``` ```` | ✅ |

> 引用块：这是一段被引用的话，用来测试 blockquote 样式。

---

文档结束。
