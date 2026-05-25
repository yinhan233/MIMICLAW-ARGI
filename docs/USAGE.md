# 项目使用说明（中文 / 可直接启动）

本说明书面向“把系统启动起来跑通效果”的场景，尽量按当前仓库的实际代码来写。

---

## 1. 项目组成

项目目前可以拆成 3 个部分：

1. **ESP32 固件（设备端）**
   - 负责传感器采集（如光照 lux）、执行控制（如 WS2812 补光灯）、联网与本地配置。
   - 代码目录：`main/`
2. **RAG 知识库服务（Python）**
   - 把农业知识（如番茄光照阈值）做索引并提供检索接口。
   - 启动脚本：`pyserver/knowledge_server.py`（默认 `:8000`）
3. **平台后端服务（Python / FastAPI）**
   - 提供用户注册登录、设备注册/绑定、遥测上报、Agent 推理、命令下发、日志查询、批量配置、演示接口等。
   - 启动入口：`pyserver/app/main.py`（默认 `:8001`）

你负责人设想的核心闭环（以光照补光为例）在平台后端中落地为：

`设备上报遥测 → 平台识别设备 → 查绑定用户/作物 → RAG 检索阈值 → Agent 推理 → 写入命令 → 设备拉取命令并执行 → ACK 回传 → 日志可查`

---

## 2. 环境要求（建议按这个来）

### 2.1 Python 版本（重要）

- 建议：**Python 3.11**
- 可用范围：**Python 3.10 ~ 3.12**

说明：依赖里包含 `FastAPI / Pydantic v2 / ChromaDB`。为了稳定，不建议使用 Python 3.13+。

### 2.2 数据库

- PostgreSQL 14+（建议）
- 需要启用扩展：`pgcrypto`（用于 `gen_random_uuid()`）

### 2.3 可选：ESP32 编译环境

如果你要上板子跑完整链路，需要 ESP-IDF（和硬件相关）。配网流程可以参考：

- [WIFI_ONBOARDING_AP.md](file:///home/bulinge/code/MIMICLAW-ARGI/docs/WIFI_ONBOARDING_AP.md)

---

## 3. 安装依赖（Python）

建议使用虚拟环境（避免污染系统 Python / Conda base）。下面给两种方式，选一种即可。

### 3.1 方式 A：venv（推荐）

```bash
cd pyserver
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -U pip
python -m pip install -r requirements.txt
```

依赖清单文件：

- [requirements.txt](file:///home/bulinge/code/MIMICLAW-ARGI/pyserver/requirements.txt)

### 3.2 方式 B：conda（如果你本来就在用 conda）

```bash
conda create -n agriagent python=3.11 -y
conda activate agriagent
cd pyserver
python -m pip install -U pip
python -m pip install -r requirements.txt
```

---

## 4. 初始化数据库（建库 + 建表）

### 4.1 创建数据库

以 `agriagent` 为例（你也可以换名字）：

```bash
createdb agriagent
```

或用 psql：

```bash
psql -U postgres -c "CREATE DATABASE agriagent;"
```

### 4.2 执行建表 SQL

建表脚本在：

- [001_initial_schema.sql](file:///home/bulinge/code/MIMICLAW-ARGI/pyserver/migrations/001_initial_schema.sql)

执行：

```bash
psql -U postgres -d agriagent -f pyserver/migrations/001_initial_schema.sql
```

这份 SQL 会：

- 创建用户/设备/绑定/遥测/命令/对话/批量任务等核心表
- 插入一些基础作物种子数据（番茄、生菜、辣椒、黄瓜、草莓）
- 插入番茄的默认阶段阈值（苗期/营养生长期/开花期/结果期）

注意：SQL 里使用了 `CREATE EXTENSION IF NOT EXISTS pgcrypto;`，需要你使用的 PostgreSQL 允许创建扩展（一般默认允许）。

---

## 5. 配置后端环境变量（建议）

平台后端读取 `pyserver/.env`（可选，但推荐明确配置）：

```ini
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/agriagent
JWT_SECRET_KEY=change-me
RAG_SERVER_URL=http://127.0.0.1:8000
```

配置读取位置：

- [config.py](file:///home/bulinge/code/MIMICLAW-ARGI/pyserver/app/config.py)

---

## 6. 启动服务（推荐顺序）

### 6.1 启动 RAG 知识库服务（端口 8000）

在一个终端中运行：

```bash
cd pyserver
python3 knowledge_server.py
```

启动成功后会输出类似：

- `listening on http://0.0.0.0:8000`
- endpoints 包含 `/health /query /reload ...`

你可以用以下命令验证：

```bash
curl -s http://127.0.0.1:8000/health
```

农业知识原文默认位置（RAG 从这里读取并构建索引）：

- `pyserver/config/agriculture/`

### 6.2 启动 平台后端（端口 8001）

在另一个终端中运行：

```bash
cd pyserver
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
```

验证：

```bash
curl -s http://127.0.0.1:8001/health
```

打开接口文档（Swagger）：

- http://127.0.0.1:8001/docs

平台后端入口：

- [main.py](file:///home/bulinge/code/MIMICLAW-ARGI/pyserver/app/main.py)

---

## 7. 快速体验：用 curl 跑通“66 lux → 补光命令”闭环

下面给一个不连 ESP32 的“本地模拟流程”，用于你先看到效果。

### 7.1 注册 & 登录

注册：

```bash
curl -s -X POST http://127.0.0.1:8001/api/v1/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"username":"zhangsan","email":"zhangsan@example.com","password":"12345678","display_name":"张三"}'
```

登录获取 token：

登录接口会返回一段 JSON，其中 `access_token` 就是后面需要用的 token。

```bash
curl -s -X POST http://127.0.0.1:8001/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"account":"zhangsan@example.com","password":"12345678"}'
```

你可以手动把输出里的 `access_token` 复制出来，临时保存为环境变量：

```bash
TOKEN="把你复制的 access_token 粘贴到这里"
```

如果你电脑安装了 `jq`，也可以一键取出（可选）：

```bash
TOKEN=$(curl -s -X POST http://127.0.0.1:8001/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"account":"zhangsan@example.com","password":"12345678"}' | jq -r .access_token)
```

### 7.2 模拟设备注册（用 MAC 换 device_id + device_token）

```bash
curl -s -X POST http://127.0.0.1:8001/api/v1/device/register \
  -H 'Content-Type: application/json' \
  -d '{"mac_address":"24:6F:28:AA:BB:CC","firmware_version":"0.1.0","hardware_version":"esp32s3-v1","capabilities":["ws2812","light_sensor"]}'
```

返回里会有：

- `device_id`
- `device_token`

同样建议你把它们复制出来，方便后续用：

```bash
DEV_ID="把 device_id 粘贴到这里"
DEVICE_TOKEN="把 device_token 粘贴到这里"
```

### 7.3 用户绑定设备

把 `DEV_ID` 替换成你刚才复制的 `device_id`：

```bash
curl -s -X POST http://127.0.0.1:8001/api/v1/devices/DEV_ID/bind \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"binding_name":"阳台番茄盆栽","mac_address":"24:6F:28:AA:BB:CC"}'
```

### 7.4 配置设备种植作物（番茄 + 开花期）

```bash
curl -s -X POST http://127.0.0.1:8001/api/v1/devices/DEV_ID/profile \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"crop_code":"tomato","stage_code":"flowering","nickname":"小番茄1号","threshold_overrides":{"light_min_lux":30000}}'
```

### 7.5 上报遥测（lux=66）

```bash
curl -s -X POST http://127.0.0.1:8001/api/v1/device/telemetry \
  -H 'Content-Type: application/json' \
  -d '{"device_id":"DEV_ID","mac_address":"24:6F:28:AA:BB:CC","metrics":{"lux":66}}'
```

### 7.6 设备拉取命令

平台会把“需要补光”的结果写入 `commands`，设备可以拉取：

```bash
curl -s "http://127.0.0.1:8001/api/v1/device/commands/pull?x_device_id=$DEV_ID&x_device_token=$DEVICE_TOKEN"
```

返回里会出现类似：

- `command_type: led_control`
- `payload: { index, r, g, b }`

### 7.7 设备 ACK 回传（执行成功）

先从上一步 `pull` 的返回里找到 `command_id`，填到 `CMD_ID`：

```bash
CMD_ID="把 command_id 粘贴到这里"
curl -s -X POST "http://127.0.0.1:8001/api/v1/device/commands/$CMD_ID/ack" \
  -H 'Content-Type: application/json' \
  -d '{"status":"done","result_payload":{"message":"turned_on"}}'
```

### 7.8 查看设备日志

```bash
curl -s "http://127.0.0.1:8001/api/v1/devices/DEV_ID/logs?log_type=telemetry"
curl -s "http://127.0.0.1:8001/api/v1/devices/DEV_ID/logs?log_type=command"
curl -s "http://127.0.0.1:8001/api/v1/devices/DEV_ID/logs?log_type=agent"
```

---

## 8. 演示接口（比赛更省事）

一键演示 “lux → 推理 → 命令”：

```bash
curl -s -X POST http://127.0.0.1:8001/api/v1/demo/run-light-check \
  -H 'Content-Type: application/json' \
  -d '{"device_id":"DEV_ID","lux":66}'
```

接口实现位置：

- [demo.py](file:///home/bulinge/code/MIMICLAW-ARGI/pyserver/app/api/demo.py)

---

## 9. 常见问题

### 9.1 端口占用

- RAG 服务默认 `8000`
- 平台后端默认 `8001`

如果被占用，启动命令里换 `--port` 即可。

### 9.2 RAG 没有命中

RAG 的索引来自 `pyserver/config/agriculture/` 下的文档。更新文档后：

- 重启 `knowledge_server.py`，或调用它的 `/reload` 端点重建索引

### 9.3 数据库连接失败

优先检查：

- PostgreSQL 是否启动
- `DATABASE_URL` 是否正确（用户名/密码/端口/库名）
- 是否执行过建表 SQL

### 9.4 pip 安装后依赖冲突

如果你在 conda 的 base 环境里直接安装，有可能出现依赖版本冲突提示。解决方式：

- 优先使用本文档的 venv / conda 新环境
- 不建议把依赖装进 conda base

---

## 10. 下一步建议（按负责人思路推进）

- 把设备端接口统一做成“设备鉴权 + 标准协议”（避免随意匿名上报）
- 把设备配置（LLM URL / model / api_key）落实到数据库并做加密存储
- 把 RAG 文档补齐（多作物、多阶段、阈值卡、控制策略卡），并形成可复用的数据结构
