# 植物知识库索引

本知识库采用三层结构，而不是单一文档。

## 第一层：结构化知识
- 路径：`/spiffs/config/agriculture/crops/`
- 作用：存放作物卡、阶段阈值、环境标准、操作规则
- 特点：适合大模型直接读取和快速决策

## 第二层：文献摘要
- 路径：`/spiffs/config/agriculture/paper_notes/`
- 作用：存放对 PDF 文献提炼后的文本笔记
- 特点：每篇文献一份摘要，保留关键结论、阈值、实验条件和限制

## 推荐文件组织
- `/spiffs/config/agriculture/crops/tomato.md`
- `/spiffs/config/agriculture/paper_notes/tomato-water-fertilizer-review.md`
- `/spiffs/config/agriculture/paper_notes/greenhouse-light-management.md`
- `/spiffs/config/agriculture/papers/2024-tomato-irrigation-review.pdf`
- `/spiffs/config/agriculture/papers/2023-greenhouse-led-study.pdf`

## 使用规则
1. 先读取结构化知识文件，再读取对应文献摘要。
2. 若摘要没有覆盖问题，再联网搜索。
3. 原始 PDF 作为资料归档和离线处理输入，不作为当前固件的一线读取来源。
4. 每新增一篇 PDF，必须新增一份同主题的摘要笔记，确保模型可读。

## 摘要模板
- 标题
- 来源
- 作物/主题
- 实验条件
- 关键发现
- 可执行阈值
- 局限性
