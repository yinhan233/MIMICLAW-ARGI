# Knowledge Server API

This repository did not previously contain a knowledge server interface document.
This file defines the current contract expected by the ESP32 `knowledge_query` tool.

For a project-local implementation, see `docs/LOCAL_KNOWLEDGE_SERVER.md`
and `scripts/knowledge_server.py`.

The local implementation now uses Chroma persistent storage with chunked retrieval,
lightweight local embeddings, and answer synthesis.

## Purpose

The ESP32 firmware calls an external REST API to retrieve agriculture knowledge,
especially for dwarf tomato cultivation, fertilization, watering, lighting, and
greenhouse management.

## Endpoint

- Method: `POST`
- URL: configured by `MIMI_SECRET_KNOWLEDGE_URL`
- Header:
  - `Content-Type: application/json`
  - `Accept: application/json`
  - `Authorization: Bearer <TOKEN>` when `MIMI_SECRET_KNOWLEDGE_TOKEN` is not empty

## Request Body

```json
{
  "query": "番茄施肥",
  "limit": 5,
  "top_k": 5
}
```

## Required Fields

- `query`: string, required
- `limit`: integer, optional, default `5`
- `top_k`: integer, optional, same value as `limit`

## Accepted Response Formats

The firmware currently accepts any of the following shapes:

### Format A

```json
{
  "answer": "番茄现阶段建议薄肥勤施，优先结合EC和土壤湿度判断。"
}
```

### Format B

```json
{
  "documents": 6,
  "chunks": 57,
  "backend": "chroma",
  "results": [
    {
      "title": "番茄施肥建议",
      "source": "tomato.md",
      "heading": "施肥判断",
      "chunk_id": "tomato.md#chunk-4",
      "snippet": "苗期控氮，花果期增加钾。",
      "score": 8.4321,
      "distance": 0.123456
    }
  ]
}
```

### Format C

```json
{
  "data": {
    "results": [
      {
        "title": "矮生番茄补光",
        "source": "paper_notes/light.md",
        "content": "日照不足时进行补光，注意总光周期。"
      }
    ]
  }
}
```

## Result Field Priority

When formatting item lists, the firmware uses:

1. `title`
2. `source`
3. `snippet`
4. `content`

If `snippet` exists, it is preferred over `content`.

## If Your Backend Uses Another Contract

If your knowledge server uses a different format, update
`main/tools/tool_knowledge_query.c`.

Typical differences:

- Request fields: `question`, `k`, `topK`, `namespace`
- Auth header: `Authorization: Token xxx`, `X-API-Key: xxx`
- Response fields: `documents`, `chunks`, `hits`, `payload`

## Minimal Example

```python
from fastapi import FastAPI

app = FastAPI()

@app.post("/query")
def query(body: dict):
    q = body.get("query", "")
    limit = body.get("limit", 5)
    return {
        "results": [
            {
                "title": f"Result for: {q}",
                "source": "demo",
                "snippet": f"Top {limit} results would be returned here."
            }
        ]
    }
```
