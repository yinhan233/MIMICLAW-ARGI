# 植物知识库索引

本目录是当前项目的**服务器端农业知识源**，供 `knowledge_server.py` 扫描、切片并构建 RAG 向量索引使用。

当前项目已经将农业知识维护主线迁移到 `pyserver/config/agriculture/`，而不是 ESP32 SPIFFS 中的本地副本。因此，新增或修改作物知识时，应优先维护本目录下的 Markdown 文件。

## 目录定位

### 第一层：结构化作物知识
- 路径：`pyserver/config/agriculture/crops/`
- 作用：存放作物卡、阶段阈值、环境标准、灌溉/施肥/补光规则
- 特点：内容结构清晰，适合被切片后直接用于 RAG 检索与规则参考

### 第二层：文献摘要
- 路径：`pyserver/config/agriculture/paper_notes/`
- 作用：存放对论文、报告、经验材料整理后的文本摘要
- 特点：保留关键结论、阈值、实验条件、限制条件，不直接依赖原始 PDF

## 当前推荐组织
- `pyserver/config/agriculture/crops/tomato.md`
- `pyserver/config/agriculture/crops/<crop_code>.md`
- `pyserver/config/agriculture/paper_notes/<topic>.md`
- `pyserver/config/agriculture/paper_notes/README.md`

说明：
- `crop_code` 建议使用英文小写文件名，例如 `tomato.md`、`cucumber.md`、`lettuce.md`
- 论文原文如果需要保留，可作为离线资料单独归档，但**当前 RAG 主流程只读取 Markdown 文本**

## 使用规则
1. 优先维护 `crops/` 下的结构化作物卡。
2. 当作物卡不足以覆盖某个问题时，再补充对应的 `paper_notes/` 摘要。
3. 新增或修改 Markdown 后，需要重建 RAG 索引，才能进入向量库。
4. `spiffs_data/config/agriculture/` 目前仅可视为历史兼容副本，不应再作为新增农业知识的主入口。

## 建议写法

### 作物卡建议包含
- 作物名称
- 生长阶段
- 温度、湿度、光照、土壤水分等关键阈值
- 灌溉判断
- 施肥判断
- 风险提示
- 建议读取顺序

### 文献摘要建议包含
- 标题
- 来源
- 作物或主题
- 实验条件
- 关键发现
- 可执行阈值
- 局限性

## 维护说明
- 本目录中的 Markdown 是农业知识的**源文件**
- 向量化结果位于 `pyserver/data/chroma_db/`
- 已索引文件清单位于 `pyserver/data/knowledge_manifest.json`
- 不要手工修改向量库数据库文件，应修改源 Markdown 后执行重建索引
