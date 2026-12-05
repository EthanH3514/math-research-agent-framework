# Math Research Agent Framework · 数学研究 Agent 框架

[English](README.md) | 简体中文

一个可复用的实验性多 Agent 数学研究框架，用于开放问题筛选、分工协作、有限预算下的证明探索、独立复核及可复现研究归档。

**v0.1 · 模板式基础框架 · MIT · 不承诺持续维护**

本仓库仅分发基础设施，初始题目目录和研究档案均为空。不包含任何既有数学研究成果、候选证明、实验数据、奖金快照、历史运行日志或真实任务锁。

## 核心功能

- 基于证据的题目筛选与优先级排序，支持单独筛选较易完成的任务。
- 基于 Git 的协作队列：独占认领、租约、代次隔离、人工确认恢复。
- 预先登记证明依赖图，并按 S/A/B/C/D 评价候选进展是否关闭关键证明缺口。
- 多条独立数学路线、精确计算、独立审查。
- 固定 Lean 目标、锁定依赖版本及正确／错误证明的校准样例。
- 追加式研究记录、可选的受信任 PR 自动合并及已退役分支的安全清理。

```mermaid
flowchart TD
  C[题目目录] --> Q[协作任务队列]
  Q --> O[主 Agent 编排]
  O --> M[独立数学研究路线]
  O --> E[精确计算与形式化]
  M --> P[候选证据]
  E --> P
  P --> R[独立数学审查]
  P --> V[确定性验证]
  R --> H[结构化研究交接]
  V --> H
  H --> G[候选研究 PR]
  G --> Q
```

框架不是独立运行的模型服务，不保证持续执行或解题成功。模型和推理强度是可配置的部署示例，运行时支持情况需要另行确认。内部评级、AI 审查及候选闭合记录不是正式的数学证明结论。

## 快速开始

使用 GitHub 的 **Use this template**（模板属性启用后可用）建立自己的独立仓库，也可以将框架文件复制到全新仓库。克隆自己的仓库，安装 Python 3.11+ 和 Git，在仓库根目录执行：

```bash
python3 tools/setup.py --run-tests
python3 tools/catalog.py validate
python3 tools/catalog.py report
python3 tools/research_runs.py --limit 10
```

初始化工具会检查本地配置、Git、题目目录和远端实际默认分支（支持 main、master 或其他合法分支），并报告本地 Codex、Lean 等命令是否存在。没有远端时可运行 `python3 tools/setup.py --offline`。默认仅检查，不修改配置、不创建任务锁、不提交、不推送，也不启动 Agent。

题目目录为空是预期行为。按 [Catalog 格式说明](catalog/README.md) 添加自己的题目和来源。

获得部署所有者的明确授权后：

1. 阅读 [Agent 规范](AGENTS.md)、[研究计划](RESEARCH_PLAN.md) 和 [启动指南](tasks/BOOTSTRAP.md)，配置可用的 Agent 运行时。
2. 确认自己的远端仓库和默认分支，执行 `python3 tools/research_queue.py status` 查看队列。第一次成功认领任务时才会自动初始化 `coordination/research-queue` 分支及 `queue.json`，无需手动创建。
3. 为并行任务设置不同 Worker ID，按照 [Goal 协作协议](tasks/GOAL.md)、[完成导向策略](tasks/COMPLETION_STRATEGY.md) 和 [研究归档协议](tasks/RESEARCH_PERSISTENCE.md) 运行有界研究轮次。
4. 默认由人工审查和合并研究 PR；确认结果已归档后再正常释放任务锁。切勿因租约过期直接抢占仍在运行的任务。
5. 依据 [Lean 验证指南与威胁模型](lean/README.md) 独立验证数学结果。

## 可选自动合并和安全边界

默认 GitHub Actions 仅运行只读 CI 测试和目录校验，不合并 PR、不删除分支，也不会自动启动研究。

如确需无人值守的候选记录归档，在阅读 [部署检查清单](docs/DEPLOYMENT.md) 和 [写入工作流示例](examples/research-merge.active.yml) 后，可以明确执行：

```bash
python3 tools/setup.py --enable-auto-merge
```

命令只在本地安装工作流并设置 `limits.auto_merge`，不会自动提交、推送或修改 GitHub 权限。请审查差异并通过独立设置 PR 合入；先在测试仓库验证 dry-run、权限、分支保护和费用，再允许自动写入。仅允许仓库所有者在同仓库中提交的合规研究 PR；外部 Fork PR 不应执行高权限代码。清理工具只处理具有匹配退役记录和完整归档证据的研究分支。自动合并不代表数学正确性。

审阅候选代码后再执行；不受信任的计算及 Lean 展开应在无凭据的隔离环境运行。涉及付费、外部提交或公开研究结果须另行获得授权，并遵守第三方材料的许可。

## 项目结构

| 目录 | 用途 |
| --- | --- |
| `tools/`、`tests/` | 任务队列、筛选、证明结构检查、合并清理和测试 |
| `lean/` | 固定目标形式化验证及校准样例 |
| `.codex/`、`tasks/`、`config/` | Agent 角色、研究流程和配置 |
| `catalog/`、`problems/`、`reports/` | 新部署的空白题目及研究归档 |
| `examples/` | 默认未启用的自动化部署示例 |

## 许可

原创框架代码和文档采用 [MIT License](LICENSE)，限于项目所有者有权授权的内容。第三方依赖及原有材料的授权见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。本模板不分发模型权重、外部数据权利或私有研究档案，不承诺后续支持。
