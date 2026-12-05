# Math Research Agent Framework · 数学研究 Agent 框架

[English](README.md) | 简体中文

一个面向数学研究的多 Agent 框架，覆盖开放问题发现、证明探索、精确计算与形式化验证。

框架围绕 Codex 和 Lean 4 构建，通过多 Agent 协作和 Git 持久化，让每一轮研究都能在已有成果的基础上继续推进。

## 核心功能

- **题目发现与排序**：建立数学猜想目录，筛选更有潜力的研究方向。
- **并行研究**：组织独立的数学证明路线、计算实验和证明审查。
- **持久化任务队列**：基于 Git 的任务认领与租约机制，协调多个 Worker，减少重复研究。
- **证明导向的进度管理**：将猜想拆解为证明义务，优先解决关键证明缺口。
- **形式化验证**：使用固定版本的 Lean 和依赖库，对照预先确定的目标命题检验候选证明。
- **自动化研究归档**：通过 PR 保存证明、实验、审查意见和后续计划，支持可选的自动合并与分支清理。

## 研究流程

```mermaid
flowchart TD
  C[题目目录] --> Q[任务队列]
  Q --> O[主 Agent 编排]
  O --> M[数学研究 Agent]
  O --> E[计算实验]
  M --> P[候选证明]
  E --> P
  P --> R[独立审查]
  P --> V[形式化验证]
  R --> H[研究交接]
  V --> H
  H --> G[Git 研究归档]
  G --> Q
```

## 快速开始

1. 点击 GitHub 的 **Use this template** 创建自己的研究仓库，并克隆到本地。
2. 安装 Python 3.11+ 和 Git，在仓库根目录运行：

   ```bash
   python3 tools/setup.py --run-tests
   ```

   初始化工具会检查项目配置，并自动识别远端默认分支。

3. 将仓库连接到 Codex，创建任务并发送以下 Prompt：

   > 阅读 AGENTS.md、RESEARCH_PLAN.md 和 tasks/BOOTSTRAP.md。初始化数学研究工作空间，筛选有潜力的研究问题，并按照项目的验证与归档协议完成一轮有界研究。

   也可以按照 [Catalog 格式说明](catalog/README.md) 添加自己感兴趣的数学问题。

如需长期并行研究，参考 [Goal Mode 指南](tasks/GOAL.md)，为每个 Worker 分配不同的 ID。第一次成功认领任务时，框架会自动初始化协调分支与任务队列。

## 研究自动化

GitHub Actions 默认运行框架测试与题目目录校验。如需配置研究 PR 自动合并和分支清理，执行：

```bash
python3 tools/setup.py --enable-auto-merge
```

审查生成的配置修改，并合入自己的研究仓库。工作流权限和部署细节见 [部署指南](docs/DEPLOYMENT.md)。

常用命令：

| 命令 | 用途 |
| --- | --- |
| `python3 tools/catalog.py report` | 查看题目排名 |
| `python3 tools/research_queue.py status` | 查看任务认领状态及研究优先级 |
| `python3 tools/research_runs.py --limit 10` | 浏览近期研究记录 |

## 文档

| 指南 | 内容 |
| --- | --- |
| [研究计划](RESEARCH_PLAN.md) | 研究生命周期与题目排序策略 |
| [Agent 规范](AGENTS.md) | Agent 分工、协作与验证 |
| [Goal Mode](tasks/GOAL.md) | 多 Worker 并行与任务协调 |
| [完成导向策略](tasks/COMPLETION_STRATEGY.md) | 证明义务拆分与进度评级 |
| [研究归档](tasks/RESEARCH_PERSISTENCE.md) | 研究记录、PR 与分支清理 |
| [Lean 验证](lean/README.md) | 形式化证明检验与校准 |
| [部署指南](docs/DEPLOYMENT.md) | 环境配置与可选自动化 |

研究记录存放在 `catalog/`、`problems/` 和 `reports/` 中。核心工具、测试与 Agent 配置位于 `tools/`、`tests/`、`.codex/` 和 `config/`。

## 许可

[MIT License](LICENSE)。第三方依赖的授权见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
