# Lean 独立验证

审阅者维护目标文件和导入清单。目标文件只定义一个封闭命题 `def frozenTarget : Prop := …`。候选文件声明 `theorem candidateProof : … := …`，可以包含普通辅助引理。两份文件都是源码主体，导入由 `--imports` 指定的模块名清单统一生成，`Init` 由 Lean 隐式导入。当前格式支持无宇宙参数的目标和候选定理。

## 固定版本与构建

| 组件 | 版本 | Git commit |
| --- | --- | --- |
| Lean | `leanprover/lean4:v4.26.0` | `d8204c9fd894f91bbb2cdfec5912ec8196fd8562` |
| mathlib | `v4.26.0` | `2df2f0150c275ad53cb3c90f7c98ec15a56a1a67` |
| lean4checker（可选） | `v4.26.0` | `6744eac6f57e4df560fed151c0be0686adc85bda` |

`mathlib-lock.json` 保存该 mathlib 提交的上游 `lake-manifest.json`，包括全部八个传递包的固定提交。验证器读取实际 Lean 二进制的 commit，核对 mathlib 与其各包的 HEAD 和 tracked 文件状态，以及 mathlib 的 manifest 和 toolchain。验证时使用明确指定的工具链、固定工作副本中的构建目录和独立临时目录。

以下命令在 Linux x86-64 的工作目录中准备所需模块，需要 Git、curl 和支持 Zstandard 的 tar。其他平台从同一发行页选择对应归档。每个新目标应构建其经审阅的导入模块。上游 mathlib 提供构建说明和预编译缓存的用法。[Lean 官方发行页](https://github.com/leanprover/lean4/releases/tag/v4.26.0) [固定提交的 mathlib 构建文档](https://github.com/leanprover-community/mathlib4/blob/2df2f0150c275ad53cb3c90f7c98ec15a56a1a67/README.md)

```sh
curl --fail --location --output lean-4.26.0-linux.tar.zst \
  https://github.com/leanprover/lean4/releases/download/v4.26.0/lean-4.26.0-linux.tar.zst
tar -xf lean-4.26.0-linux.tar.zst
export PATH="$PWD/lean-4.26.0-linux/bin:$PATH"
lean --version
git clone --depth 1 --branch v4.26.0 https://github.com/leanprover-community/mathlib4.git
git -C mathlib4 rev-parse HEAD
(cd mathlib4 && lake build +Mathlib.Algebra.Ring.Parity +Mathlib.Algebra.Ring.Int.Defs)
```

## 运行校准

在本仓库根目录运行，替换开头两个绝对路径。需要 Python 3.9 或更新版本。

```sh
verify() {
  python3 lean/verify.py \
    --lean /absolute/path/lean-4.26.0-linux/bin/lean \
    --mathlib /absolute/path/mathlib4 \
    --imports lean/calibration/imports.txt "$@"
}
verify lean/calibration/OddSquareTarget.lean lean/calibration/OddSquareProof.lean
verify lean/calibration/FalseTarget.lean lean/calibration/FalseProof.lean
verify lean/calibration/OddSquareTarget.lean lean/calibration/MismatchedProof.lean
verify lean/calibration/OddSquareTarget.lean lean/calibration/SorryProof.lean
```

| 校准 | 预期退出状态 | 结果 |
| --- | --- | --- |
| 每个奇整数的平方模 8 等于 1 | `0` | Lean 将任意奇整数归约到四种模 8 余数。独立重放通过，传递公理为 `propext`、`Quot.sound`。 |
| 去掉奇数条件的假命题 | `1` | `n = 0` 即为反例，候选 `rfl` 在 elaboration 阶段被拒绝。 |
| 同一假设下证明平方余数等于自身 | `1` | 候选可编译，独立内核检查判定其类型与冻结目标不符。 |
| 候选经辅助引理间接依赖 `sorry` | `1` | 样例关闭本地 `sorry` 警告以检查独立审计，审计发现 `sorryAx` 并拒绝。 |

## 可信比较器

可另用官方 `lean4checker` 对两个生成的模块重放。用同一 Lean 工具链在单独目录从下列固定源码构建，核对 HEAD 后运行 `lake build lean4checker`。为前述 `verify` 调用添加 `--lean4checker /absolute/path/lean4checker/.lake/build/bin/lean4checker`，同时执行比较器和冻结类型与公理检查。该版本的比较器由 mathlib 的定期 CI 使用，并与本验证器共用 Lean 内核。[lean4checker 固定源码](https://github.com/leanprover/lean4checker/tree/6744eac6f57e4df560fed151c0be0686adc85bda) [mathlib 版本化 CI 配置](https://github.com/leanprover-community/mathlib4/blob/2df2f0150c275ad53cb3c90f7c98ec15a56a1a67/.github/workflows/daily.yml)

```sh
git clone --depth 1 --branch v4.26.0 https://github.com/leanprover/lean4checker.git
git -C lean4checker rev-parse HEAD
(cd lean4checker && lake build lean4checker)
verify --lean4checker /absolute/path/lean4checker/.lake/build/bin/lean4checker \
  lean/calibration/OddSquareTarget.lean lean/calibration/OddSquareProof.lean
```

## 威胁模型与适用范围

- 验证器用独立 Lean 进程和空白构建目录编译目标与候选，两者均无法按导入路径加载对方。独立审计进程校验编译产物的直接导入，导入固定的共同基础环境，读取两份产物中的内核声明并分别重放。读取候选产物时跳过其环境扩展和初始化代码。
- 内核要求候选定理在冻结目标类型处成立，允许 Lean 的定义等价。编译将 `hasSorry` 警告提升为错误。公理收集遍历冻结目标、候选和辅助声明的内核类型与值，仅允许 `propext`、`Classical.choice` 和 `Quot.sound`。新公理、`sorryAx`、其他传递公理，以及候选提供的 `unsafe` 或 `partial` 声明都会导致拒绝。
- 信任基础包括操作系统、Lean 工具链、其内核与反序列化器、审核者控制的目标与导入清单、固定依赖以及构建产物的完整性。源码 commit 和清洁状态只验证源码锁定。使用缓存时还需信任缓存来源。校准可使用已核验的固定 mathlib 构建产物，并按需要构建 `Mathlib.Algebra.Ring.Int.Defs` 及其一项依赖。
- Lean 展开会执行宏、tactic 和其他元编程代码。这里只执行经过审阅的源码，临时目录提供构建隔离。处理对抗性候选前需另加操作系统沙箱、只读工具链和依赖、无凭据的独立进程权限与网络限制。
- 原始数学命题与冻结 Lean 表述的一致性、书面论证和来源仍需人工独立审阅。校准只验证这组固定样例。
