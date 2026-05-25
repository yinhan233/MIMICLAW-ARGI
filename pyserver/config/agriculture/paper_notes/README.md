# 文献摘要说明

这里存放的是农业资料、论文、实验记录整理后的 **Markdown 摘要**，用于服务器端 RAG 检索，不是原始 PDF 的直接存放目录。

## 为什么这样设计
- 当前项目的知识检索主线在 `pyserver` 侧，优先处理结构化文本
- Markdown 摘要更适合切片、向量化和检索命中
- 原始 PDF 可以保留作离线资料，但不应作为当前 RAG 的一线输入格式

## 与项目目录的关系
- 摘要目录：`pyserver/config/agriculture/paper_notes/`
- 作物卡目录：`pyserver/config/agriculture/crops/`
- 向量库结果：`pyserver/data/chroma_db/`
- 已索引清单：`pyserver/data/knowledge_manifest.json`

## 使用建议
1. 当作物卡中已经有稳定阈值和操作规则时，优先维护 `crops/`。
2. 当某个判断需要实验依据、文献来源或边界条件时，再补对应摘要到 `paper_notes/`。
3. 新增或修改摘要后，记得重建 RAG 索引。

## 命名建议
- 摘要文件：`主题-来源.md` 或 `作物-主题.md`
- 示例：
  - `tomato-fertilization-review.md`
  - `cucumber-light-management.md`
  - `lettuce-greenhouse-humidity.md`

## 每篇摘要建议包含
- 标题
- 来源
- 研究对象
- 实验条件
- 关键结论
- 对自动控制的启发
- 可执行阈值
- 不适用场景或局限性

## 注意
- 不要把这里当成设备端 SPIFFS 的本地知识目录
- 这里的文档属于服务器端农业知识源，应与 `spiffs_data/config/agriculture/` 的历史副本区分开
