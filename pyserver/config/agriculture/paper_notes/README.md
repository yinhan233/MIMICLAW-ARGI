# 文献摘要说明

这里存放的是 PDF 文献的可读摘要，不是原始 PDF。

## 为什么这样设计
- 当前固件已有 `read_file`，适合读取文本
- 当前固件不适合直接解析 PDF 二进制内容
- 因此推荐“PDF 原文 + Markdown 摘要”双文件方案

## 对应关系
- 原文放在：`/spiffs/config/agriculture/papers/`
- 摘要放在：`/spiffs/config/agriculture/paper_notes/`

## 命名建议
- PDF：`年份-主题-来源.pdf`
- 摘要：`年份-主题-来源.md`

## 每篇摘要建议包含
- 标题
- 来源
- 研究对象
- 实验条件
- 关键结论
- 对自动控制的启发
- 不适用场景
