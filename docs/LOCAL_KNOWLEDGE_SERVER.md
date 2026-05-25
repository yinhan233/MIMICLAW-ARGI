# 本地知识库服务

这个项目现在内置了一个基于 Chroma 的本地 RAG 风格知识库后端：

- 脚本: `scripts/knowledge_server.py`
- 默认端口: `8000`
- 查询接口: `POST /query`
- 健康检查: `GET /health`
- 重建索引: `GET /reload`

## 作用

服务会读取项目里的农业知识文件：

- `spiffs_data/config/agriculture/crops/*.md`
- `spiffs_data/config/agriculture/paper_notes/*.md`
- `spiffs_data/config/agriculture/INDEX.md`

然后进行分块、排序和摘要，返回给 ESP32 的 `knowledge_query` 工具。

## 当前能力

- Markdown 文档切块
- Chroma 持久化向量检索
- 本地哈希 embedding，无需外部模型服务
- 基于向量召回结果的轻量重排
- 基于命中片段的简要摘要 `answer`
- Chroma 数据持久化到磁盘
- 清单文件持久化到磁盘
- 支持热重载索引

## 持久化

可以做到持久化，而且现在是 Chroma 持久化。

- 向量库目录: `data/chroma_db/`
- 清单文件: `data/knowledge_manifest.json`
- 作用: 保存 chunk 向量、元数据和重建清单
- 效果: 下次启动时如果知识文件没变化，就直接复用 Chroma 持久化数据

如果你修改了农业知识 Markdown 文件，可以：

- 重启服务，或
- 访问 `GET /reload` 强制重建索引

## 启动方式

先安装依赖：

```bash
py -3 -m pip install -r scripts/requirements-knowledge.txt
```

然后在项目根目录执行：

```bash
python scripts/knowledge_server.py
```

如果你的命令是 `py`，也可以：

```bash
py scripts/knowledge_server.py
```

启动后默认监听：

```text
http://0.0.0.0:8000
```

局域网内 ESP32 应访问你电脑的实际 IP，例如：

```text
http://192.168.1.110:8000/query
```

## 当前已配置

`main/mimi_secrets.h` 已默认写成：

```c
#define MIMI_SECRET_KNOWLEDGE_URL   "http://192.168.1.110:8000/query"
#define MIMI_SECRET_KNOWLEDGE_TOKEN ""
```

如果你的电脑 IP 变化了，需要同步修改这个地址。

## 请求格式

```json
{
  "query": "番茄施肥",
  "limit": 5,
  "top_k": 5
}
```

## 返回格式

```json
{
  "query": "番茄施肥",
  "limit": 5,
  "answer": "施肥判断: 施肥前同时检查 EC、NPK 趋势和液肥桶液位 [来源: spiffs_data/config/agriculture/crops/tomato.md]",
  "documents": 6,
  "chunks": 57,
  "backend": "chroma",
  "results": [
    {
      "title": "番茄作物卡",
      "source": "spiffs_data/config/agriculture/crops/tomato.md",
      "heading": "施肥判断",
      "snippet": "施肥前同时检查 EC、NPK 趋势和液肥桶液位",
      "score": 8.4321,
      "distance": 0.123456,
      "chunk_id": "spiffs_data/config/agriculture/crops/tomato.md#chunk-4"
    }
  ]
}
```

## 验证方法

启动服务后，在电脑上访问：

- `http://127.0.0.1:8000/health`
- `http://127.0.0.1:8000/reload`

或者发一个测试请求：

```bash
curl -X POST http://127.0.0.1:8000/query ^
  -H "Content-Type: application/json" ^
  -d "{\"query\":\"番茄施肥\",\"limit\":5,\"top_k\":5}"
```

## 注意

- 这是项目内的 Chroma 本地 RAG 版本，不依赖云端向量数据库。
- 当前 embedding 是本地哈希向量，优点是简单稳定、无需联网模型；后续可以替换成更强的 embedding。
- 后续如果你要换成 ChromaDB、Milvus、DeepSeek、Qwen 或其它正式后端，只要保持 `/query` 接口兼容，ESP 端不需要大改。
