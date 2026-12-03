# ServiceLoom

把文档摘要、文件中继和定时任务编织成一套可复用的 Python 服务工具箱。

ServiceLoom 是一个基于 FastAPI、Celery、MinIO 和 MongoDB 的小型服务集合。它把日常内部工具中反复出现的通用能力抽成共享 `core`，并给出三个可直接运行、也可独立拆走的示例服务。

- **Digest**：从对象存储读取 Markdown 文档，调用 OpenAI 兼容接口生成“摘要 + 导读”，汇总成 HTML 邮件简报。
- **Relay**：提供分片上传、文件下载、日志增量读取，以及基于白名单模板的任务执行。
- **Worker**：用 Celery + Redis 编排周报、月报和临时文件清理。

## 特性

- 所有配置来自 `SERVICELOOM_` 前缀的环境变量，不包含硬编码地址或密钥。
- MinIO/S3 兼容存储、MongoDB 仓储、LLM 客户端、SMTP 通知均为可替换的独立模块。
- LLM 调用带超时、5xx 重试和 4xx 快速失败；模型输出会校验格式。
- 摘要流水线按文档隔离失败，单篇异常不会中断整批任务。
- 文件访问统一经过工作区路径校验，拒绝目录穿越。
- 任务执行只接受配置文件中的白名单命令，参数白名单校验，`shell=False`。
- 内置 pytest 测试与 GitHub Actions CI。

## 架构

```text
                        ┌──────────────────────┐
                        │      ServiceLoom     │
                        └──────────┬───────────┘
          ┌────────────────────────┼────────────────────────┐
          │                        │                        │
   ┌──────▼──────┐          ┌──────▼──────┐          ┌──────▼──────┐
   │   digest    │          │    relay    │          │   worker    │
   │  FastAPI    │          │  FastAPI    │          │ Celery+beat │
   └──────┬──────┘          └──────┬──────┘          └──────┬──────┘
          │                        │                        │
          └────────────────────────┼────────────────────────┘
                                   │
                            ┌──────▼──────┐
                            │    core     │
                            │ config/log  │
                            │ storage/db  │
                            │ llm/notify  │
                            │ celery 工厂 │
                            └─────────────┘
```

## 目录结构

```text
service-loom/
├── config/
│   └── jobs.json                 # Relay 白名单任务模板
├── src/serviceloom/
│   ├── core/                     # 共享核心
│   │   ├── config.py             # 环境变量配置
│   │   ├── logging.py
│   │   ├── models.py
│   │   ├── storage.py            # MinIO 对象存储
│   │   ├── repository.py         # MongoDB 文档仓储
│   │   ├── llm.py                # OpenAI 兼容客户端
│   │   ├── notifier.py           # SMTP 邮件通知
│   │   └── tasks.py              # Celery 工厂
│   └── services/
│       ├── digest/               # 文档摘要服务
│       ├── relay/                # 文件中继服务
│       └── worker/               # 定时任务 worker
├── tests/
├── docker-compose.yml
├── Dockerfile
└── pyproject.toml
```

## 快速开始

要求 Python 3.10 及以上。

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

启动依赖组件（Redis、MongoDB、MinIO）：

```bash
docker compose up -d redis mongo minio
```

分别启动两个 HTTP 服务：

```bash
uvicorn serviceloom.services.digest.app:app --host 0.0.0.0 --port 8080
uvicorn serviceloom.services.relay.app:app --host 0.0.0.0 --port 8081
```

启动 Celery worker（演示环境把 beat 放在同一进程，生产环境建议拆分）：

```bash
celery -A serviceloom.services.worker.tasks:celery_app worker --beat --loglevel=INFO
```

健康检查：

```bash
curl http://localhost:8080/health
curl http://localhost:8081/health
```

### 准备摘要数据

Digest 读取 MongoDB `documents` 集合中 `created_at` 位于指定时间窗内的文档，并按 `content_key` 从 MinIO 桶中取出 Markdown 正文。文档结构示例：

```json
{
  "_id": {"$oid": "65f000000000000000000001"},
  "title": "示例技术报告",
  "content_key": "docs/example.md",
  "created_at": {"$date": "2026-01-02T00:00:00Z"},
  "deleted": false
}
```

生成后的 `abstract`、`guide`、`digested_at` 会写回同一条记录。

## API

### Digest

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/health` | 健康检查 |
| POST | `/digest/run` | 处理时间窗内的文档并发送简报 |

请求示例（只渲染不发送）：

```bash
curl -X POST http://localhost:8080/digest/run \
  -H "Content-Type: application/json" \
  -d '{
    "dry_run": true,
    "recipients": ["reader@example.com"],
    "since": "2026-01-01T00:00:00Z",
    "until": "2026-01-08T00:00:00Z"
  }'
```

参数说明：

- `since` / `until`：可选，默认最近 7 天。
- `recipients`：可选，默认读取 `SERVICELOOM_DIGEST_RECIPIENTS`。
- `dry_run`：为 `true` 时返回渲染后的 HTML，但不发送邮件。

响应包含 `processed`、`skipped`、`failed`、`items` 和 `failures`，失败文档不会影响其余文档。

### Relay

配置了 `SERVICELOOM_RELAY_API_KEY` 后，除 `/health` 外的接口都需要请求头 `X-API-Key`。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/health` | 健康检查 |
| GET | `/jobs` | 查看白名单任务 |
| POST | `/jobs/{name}/run` | 执行白名单任务 |
| POST | `/uploads` | 初始化分片上传 |
| PUT | `/uploads/{id}/chunks/{index}` | 上传单个分片 |
| POST | `/uploads/{id}/complete` | 合并分片 |
| GET | `/files?path=` | 下载工作区内的文件 |
| POST | `/logs/tail` | 按偏移量增量读取日志 |

分片上传示例：

```bash
# 1. 初始化，告知文件名与分片数
curl -X POST http://localhost:8081/uploads \
  -H "Content-Type: application/json" \
  -H "X-API-Key: change-me" \
  -d '{"filename": "demo.txt", "total_chunks": 2}'

# 2. 依次上传分片（index 从 0 开始）
curl -X PUT http://localhost:8081/uploads/<upload_id>/chunks/0 \
  -H "X-API-Key: change-me" \
  --data-binary @part0.bin

curl -X PUT http://localhost:8081/uploads/<upload_id>/chunks/1 \
  -H "X-API-Key: change-me" \
  --data-binary @part1.bin

# 3. 合并
curl -X POST http://localhost:8081/uploads/<upload_id>/complete \
  -H "X-API-Key: change-me"
```

日志增量读取示例：

```bash
curl -X POST http://localhost:8081/logs/tail \
  -H "Content-Type: application/json" \
  -H "X-API-Key: change-me" \
  -d '{"path": "logs/app.log", "offset": 0, "max_bytes": 8192}'
```

响应中的 `next_offset` 可作为下一次请求的 `offset`。

## 白名单任务

`config/jobs.json` 中的任务才会被接受，API 调用方只能选择任务名，不能提交命令字符串。

```json
{
  "jobs": {
    "python-version": {
      "description": "打印当前 Python 解释器版本",
      "command": ["python", "--version"],
      "timeout_seconds": 10
    },
    "print-message": {
      "description": "回显一个受校验的参数",
      "command": ["python", "-c", "import sys; print(sys.argv[1])", "{message}"],
      "timeout_seconds": 10
    }
  }
}
```

规则：

- `command` 必须是字符串列表，以 `shell=False` 执行。
- `{name}` 是参数占位符；调用时必须提供，且不能传入未使用的参数。
- 参数值只允许字母、数字和 `_.:=@+-`，长度不超过 128。
- 单次执行超时 1–300 秒，输出超过 64 KB 会截断。
- 新增任务需要修改受信任的配置文件并重启服务。

## 配置

完整配置见 `.env.example`。常用项：

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `SERVICELOOM_STORAGE_ENDPOINT` | `localhost:9000` | MinIO 地址 |
| `SERVICELOOM_STORAGE_BUCKET` | `service-loom` | 文档桶 |
| `SERVICELOOM_MONGO_URI` | `mongodb://localhost:27017` | MongoDB 连接串 |
| `SERVICELOOM_LLM_BASE_URL` | `http://localhost:8000/v1` | OpenAI 兼容接口根路径 |
| `SERVICELOOM_LLM_MODEL` | `qwen2.5-7b-instruct` | 模型名称 |
| `SERVICELOOM_DIGEST_RECIPIENTS` | 空 | 逗号分隔的收件人 |
| `SERVICELOOM_SMTP_HOST` | `localhost` | SMTP 地址 |
| `SERVICELOOM_RELAY_WORKSPACE` | `./data/relay` | 文件中继工作区 |
| `SERVICELOOM_RELAY_API_KEY` | 空 | 为空时不启用鉴权 |
| `SERVICELOOM_MAX_UPLOAD_BYTES` | `536870912` | 单次上传总大小上限 |
| `SERVICELOOM_CELERY_BROKER_URL` | `redis://localhost:6379/0` | Celery broker |

## 安全边界

- 所有文件操作都限制在 `SERVICELOOM_RELAY_WORKSPACE` 内，路径解析后再次校验。
- Relay 写接口建议始终配置 `SERVICELOOM_RELAY_API_KEY`，并在反向代理层启用 TLS。
- 任务只能来自受信任的 `jobs.json`，没有任意 shell、管道或重定向。
- 上传有分片数、单请求大小和总大小限制。
- 密钥、SMTP 密码和模型 Token 只通过环境变量注入，不进入仓库。
- Digest 会把文档正文发送给配置的模型服务，请确认数据合规要求。

## 开发与测试

```bash
pip install -e ".[dev]"
pytest
ruff check src tests
```

测试覆盖配置读取、摘要解析与流水线、白名单任务、路径校验、分片上传、日志读取和 HTTP 接口，不依赖外部 MinIO/MongoDB/Redis。

## Docker Compose

```bash
docker compose up --build
```

| 服务 | 端口 | 说明 |
| --- | --- | --- |
| digest | 8080 | 文档摘要 API |
| relay | 8081 | 文件中继 API |
| worker | - | Celery worker + beat |
| mongo | 27017 | MongoDB |
| minio | 9000 / 9001 | 对象存储 / 控制台 |
| redis | 6379 | Celery broker |

Compose 中的 `change-me`、`minioadmin` 仅用于本地演示，部署前必须替换。

## English Summary

ServiceLoom is a compact Python service toolkit that bundles three reusable services in one monorepo: an LLM-powered document digest pipeline, a sandboxed file relay with chunked uploads and allowlisted jobs, and a Celery worker for scheduled tasks. Shared infrastructure—configuration, logging, MinIO storage, MongoDB repositories, an OpenAI-compatible client, SMTP notifications, and a Celery factory—lives in `core`. The project ships with tests, Docker images, and GitHub Actions CI, and is licensed under Apache-2.0.

## License

Copyright 2026 Marco. Licensed under the [Apache License 2.0](LICENSE).
