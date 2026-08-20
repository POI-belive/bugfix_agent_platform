# 部署与运行设计

文档状态：Draft  
版本：0.2  
日期：2026-07-23

## 1. 目标

- 开发机和测试服务器使用一致的容器。
- 一条 Compose 命令启动依赖。
- 服务器无需手工安装 Python、Hermes、PostgreSQL 或 Redis。
- 数据、Skill、工作区和日志使用独立 Volume。
- 第一阶段支持本地目录输入。
- 后续可迁移到 Kubernetes，但第一阶段不实现。

## 2. 官方 Agent Server 的 License 约束

### 本地开发

`langgraph dev`：

- 启动轻量本地 Agent Server。
- 可连接 LangSmith Studio。
- 需要 LangSmith API Key。
- 默认使用开发态内存服务。
- 适合第一阶段图调试。

### Docker Standalone Agent Server

官方 Standalone Agent Server：

- 可通过 Docker/Docker Compose 部署。
- 需要 PostgreSQL。
- 需要 Redis。
- 需要 `LANGSMITH_API_KEY`。
- 需要 `LANGGRAPH_CLOUD_LICENSE_KEY`。
- 启动时需要访问 LangChain License/Usage 服务，除非具备相应离线授权。

普通 LangSmith 账号不自动包含 Standalone Server License。当前已确认尚未取得该 License。

### PostgreSQL 的 Docker 部署可行性

PostgreSQL 非常适合 Docker / Docker Compose 部署。后续若进入正式服务化阶段，可使用官方
`postgres` 镜像、独立数据卷和健康检查完成部署：

```yaml
postgres:
  image: postgres:16
  environment:
    POSTGRES_DB: bugfix_agent_platform
    POSTGRES_USER: bugfix
    POSTGRES_PASSWORD: ${BUGFIX_POSTGRES_PASSWORD:?请配置数据库密码}
  volumes:
    - postgres-data:/var/lib/postgresql/data
  healthcheck:
    test: ["CMD-SHELL", "pg_isready -U bugfix -d bugfix_agent_platform"]
    interval: 10s
    timeout: 5s
    retries: 12
```

当前阶段暂不把 PostgreSQL 加入默认 Compose，因为测试版仍使用 `langgraph dev`、
本地文件和 LangSmith Trace 验证核心工作流。数据库会在需要长期保存 Run、Checkpoint、
Skill 事件、审计日志或正式 Agent Server 部署时接入。

## 3. 部署路径

### 路径 A：获得 Agent Server License

推荐目标：

```mermaid
flowchart LR
    Studio["LangSmith Studio"]
    Graph["LangGraph Agent Server"]
    Hermes["Hermes API"]
    Postgres["PostgreSQL"]
    Redis["Redis"]
    Sandbox["Sandbox Runner"]

    Studio --> Graph
    Graph --> Hermes
    Graph --> Postgres
    Graph --> Redis
    Graph --> Sandbox
```

Compose 服务：

```text
langgraph-api
hermes-readonly
hermes-fixer
postgres
redis
sandbox-runner
```

若后续继续按角色拆分 Profile，可扩展 Hermes 服务，LangGraph 节点和工作流不需要随之修改。

### 路径 B：暂未获得 License

第一阶段已选择此路径：

- 使用 `langgraph dev` + Studio 开发和演示。
- 只读/可写两个 Hermes 权限服务、Sandbox Runner 和配套依赖使用 Docker。代码 Fixer
  与测试工程师共享可写权限域，其余 Agent 使用只读权限域。
- Hermes 固定调用内部 Model Gateway；Model Gateway 可热切换 DeepSeek、OpenAI
  或 Claude/Anthropic。
- PostgreSQL、Redis 可以通过 Docker 验证基础设施适配器，但不宣称已形成官方正式 Agent Server 部署。
- 现阶段不启用业务数据库；后续需要持久化 Run、Checkpoint、Artifact 索引和 Skill
  事件时，优先使用 PostgreSQL。
- 不把 `langgraph dev` 当作生产部署。

若必须在无 License 条件下部署正式服务，需要评估自建 FastAPI + OSS LangGraph Checkpointer/Store 的方案；该方案无法直接获得完整 Agent Server 能力，并可能影响 Studio 集成，不作为默认选择。

## 4. Volume 规划

```text
postgres-data
redis-data
artifact-data
workspace-data
hermes-readonly-data
hermes-fixer-data
```

Bind Mount：

```text
./backend/skills/project -> /opt/bugfix/skills/project:ro
./backend/.runtime/hermes-generated-skills -> /opt/data/skills:rw
用户选定源目录 -> Workspace Manager 只读访问
```

不将整个宿主机目录或用户 Home 挂入 Hermes。

## 5. 网络

建议网络分区：

- `control-net`：Agent Server、Postgres、Redis。
- `agent-net`：Agent Server 到 Hermes。
- `sandbox-net`：Sandbox 默认禁止外网，按工具策略开放。
- Hermes 到第三方模型 API 只允许必要域名。

Hermes API 仅暴露到 Compose 内部网络，不映射公网端口；调试时可绑定 `127.0.0.1`。

## 6. Secret

第一阶段 `.env` 仅用于本地开发，并提供 `.env.example`：

```text
LANGSMITH_API_KEY
LANGSMITH_PROJECT
HERMES_API_SERVER_KEY
BUGFIX_MODEL_GATEWAY_API_KEY
LOCAL_PROJECTS_ROOT
```

`LANGGRAPH_CLOUD_LICENSE_KEY` 不属于第一阶段必填项；取得 Standalone Agent Server License 后再加入正式部署 Secret。

第三方模型 API Key、Base URL、Provider 和模型名不写入 Compose `.env`，通过前端
“模型配置”页面写入 `backend/.runtime/model-gateway/config.json` 并热生效。

正式服务器使用 Docker Secret 或平台 Secret，不把真实值写入镜像和 Git。

## 7. Trace 数据

启用 LangSmith Tracing 后，Prompt、Bug 内容、Agent 输入输出、工具结果和部分代码/测试日志可能上传到 LangSmith。

建议：

- 使用独立 LangSmith Project。
- 设置数据保留周期。
- 在 Trace Sanitizer 中过滤 Key、Token、Cookie 和凭据。
- 对源代码内容设置最大长度。
- Artifact 大文件只记录引用。
- 在正式接入真实客诉前完成公司数据合规确认。

关闭 Tracing 时：

- Studio 仍能连接本地 Agent Server并查看当前交互。
- 不会在 LangSmith 中形成完整的长期 Trace、跨 Run 查询、评测数据集和生产观测历史。

当前需求选择开启 Tracing。

## 8. 健康检查

- Agent Server：`/ok`。
- Hermes：`/health` 与 `/health/detailed`。
- PostgreSQL：`pg_isready`。
- Redis：`redis-cli ping`。
- Sandbox：受限健康命令。

Compose 使用健康状态控制启动顺序。

## 9. 构建与版本固定

- Python 依赖使用 Lock 文件。
- Hermes 固定版本或 Commit，不使用浮动 `latest`。
- LangGraph/CLI/Agent Server 固定兼容版本。
- Docker Base Image 固定主版本和 Digest。
- Prompt、Agent Spec、项目 Skill 与应用版本共同发布。
- 生成 Skill 位于数据卷，不随镜像回滚。

## 10. 备份和清理

- PostgreSQL 定期备份。
- `backend/.runtime/hermes-generated-skills` 单独备份。
- Workspace 和 Artifact 按 TTL 清理。
- 失败 Run 默认保留更长时间用于诊断。
- 删除 Run 时明确区分 Trace、Checkpoint、Artifact 和 Workspace。

## 11. 官方参考

- [LangGraph CLI](https://docs.langchain.com/langsmith/cli)
- [Standalone Agent Server](https://docs.langchain.com/langsmith/deploy-standalone-server)
- [LangSmith 数据与隐私](https://docs.langchain.com/langsmith/data-storage-and-privacy)
- [LangSmith Studio 本地开发](https://docs.langchain.com/langsmith/quick-start-studio)
