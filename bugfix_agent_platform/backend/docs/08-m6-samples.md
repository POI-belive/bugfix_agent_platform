# M6 真实 Bug 样例验收

文档状态：Draft  
版本：0.1  
日期：2026-07-30

## 1. 目标

M6 用真实 Python 样例项目验证第一阶段工作流是否具备可演示、可回归的闭环能力：

- 样例项目中确实存在待修复 Bug。
- 工作流只修改隔离工作区，不污染源项目。
- 能走通成功修复、测试失败返工、信息不足人工补充、Reviewer 拒绝返工和人工批准。
- 运行结果能生成 Patch、summary 和 Skill 观测信息。

## 2. 样例项目

样例位于 `backend/sample_projects/python`：

| 项目 | Bug | 验证重点 |
|---|---|---|
| `division_bug` | `safe_divide(10, 0)` 静默返回 `0` | Happy Path、人工批准、产物生成 |
| `slug_normalizer` | Slug 包含连续或首尾 `-` | 测试失败后进入第二轮返工 |
| `price_cart` | 购物车总价忽略 `quantity` | Reviewer 拒绝后进入完整 Repair Team |
| `ambiguous_stats_bug` | `average([])` 静默返回 `0.0` | 输入很模糊时请求人工补充，补充后继续 |

每个项目都包含：

- `BUG.md`：Agent 可读取的项目内问题线索。
- `pyproject.toml`：pytest 配置。
- `src/`：带缺陷的生产代码。
- `tests/`：初始测试，通常只覆盖正常路径，故意缺少 Bug 回归测试。

## 3. 自动化验收

运行 M6 专项测试：

```bash
cd /Users/zyb/Documents/技术调研/bugfix_agent_platform
conda activate bugfix_agent_platform
pytest backend/tests/test_m6_samples.py -q
```

该测试覆盖：

1. 四个样例项目源码确实保留了真实缺陷。
2. `division_bug` 能修复到人工审批，批准后生成 Patch 和 summary。
3. `slug_normalizer` 第一次测试失败后进入第二轮修复，再进入人工审批。
4. `ambiguous_stats_bug` 在信息不足时触发人工补充，补充后继续修复。
5. `price_cart` 第一次 Reviewer 拒绝后进入完整修复团队，第二轮通过审批前门禁。

运行后端全量测试：

```bash
pytest backend/tests
```

## 4. 前端/真实 Hermes 验证输入

在前端“发起修复”页面选择任一项目，例如：

```text
backend/sample_projects/python/division_bug
```

或在项目白名单 `BUGFIX_LOCAL_PROJECTS_ROOT=sample_projects/python` 下填写相对路径：

```text
division_bug
```

测试命令：

```text
python -m pytest -q
```

对于 `ambiguous_stats_bug`，可以刻意只填写项目路径和测试命令，观察分诊阶段是否根据
`BUG.md` 推断问题；证据不足时应进入“人工处理”标签页请求补充。

## 5. 当前边界

- M6 自动化验收默认使用 Fake Runtime，保证不受模型网络和 API Key 影响。
- Fake Runtime 会对隔离工作区执行真实文件修改，因此仍能验证 Patch、质量门禁、
  返工路由和产物生成。
- 真实 Hermes 模式下，样例项目和 BUG.md 可直接复用，但模型表现仍需单独记录。
- Skill 二次复用目前只有文件级观测能力；严格的“某轮命中了哪个 Skill”证据将在后续
  从 Hermes 事件、工具调用或 Prompt 上下文中增强。
