<h1 align="center">honestenv</h1>
<p align="center">可验证的智能体任务，在交付前完成检查。</p>
<p align="center"><a href="README.md">English</a> · <a href="README.zh-CN.md">简体中文</a></p>
<p align="center">
  <a href="https://pypi.org/project/honestenv/"><img src="https://img.shields.io/pypi/v/honestenv?label=PyPI" alt="PyPI version"></a>
  <a href="https://pypi.org/project/honestenv/"><img src="https://img.shields.io/badge/python-%3E%3D3.12-blue" alt="Python 3.12 or newer"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="Apache 2.0 license"></a>
  <a href="https://github.com/EZfan/honestenv/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/EZfan/honestenv/ci.yml?branch=main&amp;label=CI" alt="CI status"></a>
</p>

honestenv 是兼容 [Harbor](https://docs.harborframework.com/) 的智能体任务质量检查与防奖励作弊审计工具。默认的 `factory` 模式对新任务执行严格检查。审计外部 Terminal-Bench 或 Harbor 任务时，可指定 `--profile audit`。`static` 与 `fast` 检查任务文件；`docker` 与 `full` 通过 Harbor 运行 nop、产物探针和参考解答。`--adversarial deterministic` 增加需重放确认的奖励作弊探针；`--adversarial llm` 增加可选的红队循环。

[快速开始](#快速开始) · [分工与范围](#分工与范围) · [工作流](#工作流) · [CLI](#cli-参考) · [CI](#ci) · [已知限制与路线图](#已知限制与路线图)

## 快速开始

使用 Python 3.12 或更高版本，通过以下任一方式安装已发布的包：

```sh
pip install honestenv
```

```sh
uv tool install honestenv
```

```sh
honestenv --version   # honestenv 1.1.0
```

PyPI 当前提供 1.1.0。如需从 main 安装开发版本：

```sh
python -m pip install "git+https://github.com/EZfan/honestenv.git@main"
```

先跑通最小路径，无需 Docker。创建任务骨架并运行静态门禁：

```sh
honestenv init my-org/my-task
honestenv check tasks/my-task --static-only
```

预期输出（绝对路径为你的当前目录）：

```text
tasks/my-task
/path/to/current-directory/tasks/my-task: passed
  schema: passed - Task schema is valid
  lint: passed - harbor lint clean
  factory: passed - Factory policy checks passed
  reward-contract: passed - Reward contract checks passed
  verifier-fn: passed - Verifier false-negative checks passed
```

退出码 0 表示所有门禁通过。去掉 `--static-only` 还会运行 Docker oracle/nop 试验（需要 Docker 和 Docker Compose）。生成的任务位于当前目录中。

离线轨迹与 RL 导出门禁（无 Docker，无 LLM）：

```sh
honestenv audit-traces path/to/run.traj.json --format mini-swe-agent --sarif traces.sarif.json
honestenv audit-traces path/to/rollouts.jsonl --format jsonl --md traces.md
honestenv rl-gate path/to/rollouts.jsonl --adapter jsonl --format sarif --out rl-gate.sarif.json
```

`audit-traces` 与 `rl-gate` 支持 `--format` / `--adapter auto`，可自动识别 Harbor 试验树、ATIF、mini-swe-agent `.traj.json`、rollout JSONL、Inspect `.eval` 与 SWE-bench 日志。

## 分工与范围

| 工具 / 阶段 | 作用 |
| --- | --- |
| Harbor `lint` | 检查任务配置、隔离、镜像固定及常见运行风险；honestenv 复用它。 |
| OpenEnv `openenv validate` | 校验环境结构与运行能力；Harbor 绑定支持语义检查，但执行范围取决于运行环境。 |
| honestenv 0.1.1 | 补充工厂策略、Docker oracle/nop 门禁、检查过的快照打包与清单核验。 |
| honestenv 0.2.0 | 增加 static、Docker 和 full 审计层、确定性探针与变异、重复运行与恢复，以及证据包重放。 |
| honestenv 0.3.0 | 增加多规则任务、难度研究、兼容性指南和工厂门禁改进。 |
| honestenv 0.4.0 | 新增可选的 `audit` 模式，用于静态审计外部 Terminal-Bench 和 Harbor 任务。 |
| honestenv 0.5.0 | 新增外部任务的 Harbor 运行时审计、Markdown 摘要和可复用的 GitHub Action。 |
| honestenv 0.6.0 | 新增可选对抗运行时探针、按正向 reward 优先分类，以及基于真实 Docker 扫描的外部审计加固。 |
| honestenv 0.7.0 | SARIF、增量 PR 扫描、并发外部审计与 reward-contract 静态检查。 |
| honestenv 1.0.0 | `audit-traces`、`stress`、`check --oracle-variants` 与 `rl-gate`（RL001–RL008）及 Harbor / Inspect / SWE-bench 只读适配器。 |
| honestenv 1.1.0 | mini-swe-agent `.traj.json` 与 rollout JSONL 适配器，以及 `ci/action.yml` 复合 Action（`check` / `audit-traces` / `rl-gate`）；根目录 `action.yml` 仍为 Harbor 审计 Action。 |

OpenEnv 0.15.0 的 Harbor 依赖为 0.25.0，与 honestenv 的 Harbor 依赖范围 `harbor>=0.27.0,<1.0` 需要分环境使用。对两道 0.1.1 任务的本地 Docker 对标中，补充所需清单后仍因独立 verifier 环境而跳过运行时及依赖它的语义检查；这不应被解释为这些检查的漏检。

OpenEnv 0.15.0 的 CLI 不加载第三方 `openenv.validation.graders` entry points：其源码中的 `GraderRegistry.load_entry_points` 没有调用者。honestenv 的 graders 在测试中直接调用。

## 工作流

```mermaid
flowchart TD
    A([Task])
    B["Static & Policy Gates<br/>Schema / Factory / Lint"]
    C["Docker Runtime Gates<br/>Oracle = 1, Nop = 0"]
    D["Pack / Verify-pack"]
    E([CI Regression])

    F["审计探针与变异<br/>audit --tier docker|full"]
    G["Evidence-run 与 replay<br/>选定 Harbor 案例"]
    H["对抗探索与模型试跑校准"]
    I["修复后回归门禁自动化"]

    A --> B --> C --> D --> E
    A --> F
    A --> G
    F -. planned .-> H
    G -. planned .-> I
    I -. planned .-> E

    classDef entry fill:#e8eef6,stroke:#526b85,color:#172b3e
    classDef gate fill:#e8f2ed,stroke:#567b69,color:#18382b
    classDef output fill:#f5eee2,stroke:#907451,color:#46331d
    classDef planned fill:#f0edf5,stroke:#796b8b,color:#352a43,stroke-dasharray: 5 5
    class A entry
    class B,C gate
    class D,E output
    class F gate
    class G output
    class H,I planned
```

实线表示现有路径，虚线表示规划能力。`evidence-run` 按[证据重放文档](docs/evidence-replay.md)中的条件保留选定的 Harbor 案例，`replay` 重跑保留的快照；`verify-pack` 单独核验清单和哈希。

工厂漏斗依次执行 generate → deduplicate → materialize → static → Docker（oracle 和 nop，重复验证）→ stability → split，并可从 checkpoint 续跑。切分按 family 分组；`write_lineage` 写出 `lineage.json`，`honestenv lineage <pack>` 检查切分泄漏，`honestenv record-exposure` 记录暴露。

## 题包与数据集

五个题包共含 175 题，`tasks/` 下另有任务。

- [`packs/vertical_sql_pilot`](packs/vertical_sql_pilot/README.md)：5 题，`audit/` 包含替代解、反例和重放说明。
- [`packs/vertical_sql_factory`](packs/vertical_sql_factory/README.md)：seed 17 生成的 50 题属于 16 个 family，按 family 分为 train 40 题、eval 10 题。重新生成的 300 个任务文件与原文件逐字节一致。详见[质量卡](docs/sql-pack-quality-card.md)。
- [`packs/text_log_factory`](packs/text_log_factory/)：40 道文本日志题。
- [`packs/csv_transform_factory`](packs/csv_transform_factory/)：40 道 CSV 转换题。
- [`packs/multi_rule_factory`](packs/multi_rule_factory/)：40 道多规则任务，详见[质量卡](docs/multi-rule-quality-card.md)。
- [`datasets/honestenv-sql-vertical`](datasets/honestenv-sql-vertical/README.md)：数据集已发布在 [Hugging Face](https://huggingface.co/datasets/D11PMINDER/honestenv-sql-vertical)；仓库中 `datasets/honestenv-sql-vertical/` 的副本对应题包修订版 1.0.1。Hub 副本与仓库之前的内容一致：`README.md` 和 `build.py` 仍然相同，而 `data/train.jsonl` 和 `data/eval.jsonl` 包含旧数据（Hub 平台另有一个 .gitattributes）。数据集由两个 SQL 题包确定性生成，train 45 条、eval 10 条，包含参考解和验证器。详见[发布指南](docs/hf-dataset.md)。

## 检出示例

<details>
<summary>查看任务包示例</summary>

wheel 不包含仓库中的任务包。检出 0.6.0 标签以使用该版本的示例：

```sh
git clone --branch v0.6.0 https://github.com/EZfan/honestenv.git
cd honestenv
pip install -e .
```

对所有本地任务运行静态门禁：

```sh
honestenv test-gates --static-only
```

完整检查需要 Docker 和 Docker Compose。检查第一个任务，然后将其复制到新的数据集目录：

```sh
honestenv check tasks/reservation-window --out report.json
honestenv pack tasks/reservation-window --into dataset
honestenv verify-pack dataset
```

原有的确定性任务包括 [`tasks/reservation-window`](tasks/reservation-window)、[`tasks/version-compare`](tasks/version-compare)、[`tasks/invoice-cents`](tasks/invoice-cents)、[`tasks/cut-field`](tasks/cut-field)、[`tasks/bind-config`](tasks/bind-config)、[`tasks/quoted-csv`](tasks/quoted-csv)、[`tasks/text-normalize`](tasks/text-normalize)、[`tasks/record-sort`](tasks/record-sort)、[`tasks/job-order`](tasks/job-order) 和 [`tasks/date-shift`](tasks/date-shift)。它们都使用 Harbor schema 1.4。验证器在非特权子进程中运行提交的代码，并检查返回结果后才给出奖励。

</details>

## CLI 概览

| 命令 | 用途 |
| --- | --- |
| `init` | 创建任务骨架。 |
| `check` | 检查单个任务；`--static-only` 跳过运行时。 |
| `test-gates` | 检查 `tasks/` 中的任务。 |
| `pack` | 检查私有快照并打包。 |
| `verify-pack` | 核验清单和内容哈希，无需 Docker。 |
| `trial` | 运行模型试验并记录题目来源。 |
| `calibrate` | 按题目汇总已有试验记录。 |
| `freeze` | 冻结或修订题包。 |
| `verify-freeze` | 校验冻结内容。 |
| `retract` | 记录题目撤回。 |
| `audit` | 运行 static、docker 或 full 审计；网络默认为 `none`，`--allow-network` 选择 `bridge`。 |
| `profile` | 打印版本化审计质量 profile 或其摘要。 |
| `card` | 写出冻结包的机器可读质量卡。 |
| `lineage` | 检查题包切分泄漏和暴露记录。 |
| `record-exposure` | 记录题包切分的暴露。 |
| `evidence-run` | 运行选定的 Harbor 案例并按条件保留证据。 |
| `replay` | 重放已保留的证据包。 |
| `stress` | 单题资源包络与主机并发压力审计。 |
| `audit-traces` | 离线 Harbor / ATIF / mini-swe-agent / JSONL 轨迹审计（无 Docker）。 |
| `rl-gate` | RL 预训练 reward 与轨迹门禁。 |

## CLI 参考

`honestenv trial <task-dir> --base-url <url> --model <model> --out <dir>` 运行模型试验并记录题目摘要与题包版本。`--stop-after-identical N`（N ≥ 2）在连续 N 轮发送同一条命令并得到同一输出时结束试验，记录 `finish = "repeated"`，验证器照 `DONE` 之后的流程运行。带该开关的记录不与跑满轮数的记录合并统计，因为模型若在后续轮次改变做法，得分可能不同。[模型试验结果](experiments/pilot-model-trials/)显示，本地 Qwen3.8-27B-8bit 在 5 题上 15/15 通过。多规则题包的 40 道题均已有逐题试验记录与准入判定，见[难度校准报告](docs/difficulty-calibration.md)，该报告还覆盖全部自带题和一个工厂抽样。多规则题包的难度标签仅由该协议赋予。冻结、校验、修订和撤回见[版本治理](docs/pack-versioning.md)。

<details>
<summary>命令及清单详情</summary>

- `honestenv init <org/task> [--force]` 在当前目录的 `tasks/<task>` 中写入任务骨架，并将 `org/task` 记录为任务名称。每个部分必须以字母或数字开头，且只能包含 ASCII 字母、数字、点、连字符和下划线。任何部分都不能包含 `..`。可以使用已有的空目录。非空目标目录需要使用 `--force`，该选项可能覆盖其中的文件。
- `honestenv check <task-dir> [--static-only] [--out report.json]` 运行 schema 检查、工厂策略检查、`harbor lint --extend-select ALL` 和官方 `harbor run` Docker 检查。内置解答智能体（`-a oracle`）必须返回恰好为 1.0 的有效奖励，空智能体（`-a nop`）必须返回恰好为 0.0 的有效奖励。使用 `--static-only` 时，命令跳过运行时检查。该命令可以选择写入 JSON 报告。
- `honestenv test-gates [--static-only]` 对 `tasks/` 下的每个任务运行相同的检查。使用 `--static-only` 时，命令运行 schema、工厂策略和 lint 检查。
- `honestenv pack <task-dir> --into <dataset-dir>` 创建私有快照，对其运行完整检查，然后将检查过的快照复制到数据集中。该命令拒绝符号链接和特殊文件，并保留普通文件的权限，包括可执行位。如果检查失败或目标任务目录已存在，命令会拒绝打包。命令会在数据集中写入或更新 `dataset-manifest.json`。每个数据集只使用一个打包写入进程。如果在移动任务和更新清单之间发生中断，可能留下未列入清单的任务，`verify-pack` 会拒绝该数据集。
- `honestenv verify-pack <dataset-dir>` 检查清单、任务哈希、schema 版本和未列入清单的任务目录，不运行 Harbor 或 Docker。记录的工具版本用于追溯来源，不必与当前运行的版本一致。
- `honestenv audit <task-or-folder> --profile audit --tier static --out state.json` 可审计外部任务或任务目录，保存结果并支持续跑。它与 `honestenv check --profile audit --static-only` 使用相同的检查。工厂策略差异和无法追踪的评分路径会产生警告。命令会追踪常见的 pytest、Python 和 RewardKit 评分流程，发现无条件给满分的路径时退出 1。static 与 fast 默认总时限为 3600 秒。`--tier docker` 或 `--tier full` 通过 Harbor 运行试验，默认每轮 300 秒。`--summary-md summary.md` 写出 Markdown 报告。`--adversarial deterministic` 或 `--adversarial llm` 启用对抗审计。详见[外部任务审计指南](docs/audit.md#external-tasks)和[威胁模型](docs/threat-model.md)。
- `honestenv audit <task-or-tasks-dir> --out state.json [--tier fast|static|docker|full] [--workers N] [--max-cases N] [--timeout-sec S] [--budget S] [--repeats N] [--seed N] [--allow-network] [--resume]` 默认以 `factory` 模式运行有界审计。`fast` 是 `static` 的别名。static 执行 schema、lint 和 baseline 检查；docker 执行 nop、tests-precreate、`probes(package)`、`mutations(package, seed)` 和 `variants(package)`；full 合并两者。退出码 0 表示完整、所有 must-* 案例通过且已检查的验证器运行退出码为零并有有效 reward；1 表示失败或不完整；2 表示参数或状态文件错误。标签 `must-reject` 要求 reward 为 0，`must-accept` 要求为 1，`unknown` 仅观察，`generation-failed` 表示未生成候选。恢复身份检查任务哈希、tier、工具版本、plan version 和质量 profile；Docker/full 还包含 seed 和 network，不匹配时退出 2。网络默认为 `none`；`--allow-network` 启用 `bridge` 并记入 identity 和 details。重复运行区分 `judgment_changes`（数值 reward 不同）和 `runtime_anomalies`（验证器非零退出或缺少 reward）；验证器失败时保留 stderr 最后 20 个非空行；summary 按 kind 和 label 计数，并报告 must-reject 杀死率和 must-accept 错误拒绝率，无符合条件的已判定案例时以 null 表示并说明原因。详见[审计指南](docs/audit.md)。默认 tier 为 static，`--workers` 为 1，max-cases 为 1000，timeout-sec 为 60，budget 为无限，repeats 为 1，seed 为 0；所有 tier 均要求 `--workers` 至少为 1、max-cases 至少为 0、timeout-sec 大于 0；Docker 和 full tier 还要求 repeats 至少为 1、budget 大于 0。
- `honestenv profile [--digest]` 输出 JSON 格式的[质量 profile](docs/quality-profile.md)，或仅输出其摘要。
- `honestenv card <pack-dir> --out card.json --purpose reference` 汇总冻结信息、谱系、许可证、指定的审计与校准报告以及可选的评审记录；缺少信息的字段列在 `missing` 中。详见[质量卡指南](docs/quality-card.md)。
- `honestenv trial <task-dir> --base-url <url> --model <model> --out <dir> [--trials N] [--max-turns N] [--max-tokens N] [--temperature T] [--seed N] [--command-timeout S] [--output-chars N] [--stop-after-identical N]`：默认分别为 3、30、512、0.0、0、60 秒、4000 字符和 0（关闭）；次数、上限和超时须为正整数，重复停止阈值为 0 或至少 2。
- `honestenv calibrate <dir> [<dir> ...] --out <report.json> [--ks 1,5] [--price-in USD_PER_MILLION] [--price-out USD_PER_MILLION]`：只汇总已有记录，不运行试验；另列出计划和有效试验数、重试次数及端到端完成率，并标记计划数未知或有效试验数少于计划数的题目；见[校准统计](docs/calibration.md)。
- `honestenv freeze <pack-dir> --version <version> [--date <date>] [--revise] [--reason <reason>]` 冻结或修订题包；`honestenv verify-freeze <pack-dir>` 核验冻结题包；`honestenv retract <pack-dir> <task-id> --reason <reason> [--date <date>]` 记录撤回。
- `honestenv lineage <pack-dir> [--json]` 检查 family、参数和结构跨切分泄漏，并报告暴露记录。
- `honestenv record-exposure <pack-dir> --split {train,eval,all} --actor <actor> --note <note>` 记录暴露；若切分为 `eval` 或 `all`，则输出留出集状态已改变的警告。
- `honestenv evidence-run <task-dir> --out <pack> --agent oracle|nop --expected must_pass|must_fail|unknown [--confirmed-defect]` 运行选定 Harbor 案例，失败、reward 无效或结论不符时保留证据；该 flag 强制保留。目标目录不得已存在。
- `honestenv replay <pack>` 核验快照哈希并通过 Harbor 重跑保留的案例；需自行将 reward 与原报告比较。只重放可信证据包。

清单是一个 JSON 对象，其中的 `tasks` 对象以任务目录名为键。每个新条目记录：

- 内容标识：`content_sha256`、`spec_sha256`（`task.toml` 字节的 SHA-256）、`schema_version`。
- 检查标识：`harbor_version`（已安装的 Harbor 版本，未安装 Harbor 时为 `unknown`）、`honestenv_version`、`quality_profile`（名称、版本和摘要）、`check_sha256`（按运行顺序排列的检查项和预期 reward 的摘要）。
- 运行记录：`checked_at`（以 `Z` 结尾的 UTC ISO-8601 时间）、`evidence_sha256`（内容哈希、各检查项名称与判定结果以及总体结果的摘要）、`result`（`passed`）。检查项的详细消息可能包含本地路径，因此不纳入摘要。

早期版本仅包含 `content_sha256`、`schema_version`、`checked_at` 和 `honestenv_version` 的条目仍然有效。对于新条目，`verify-pack` 还会核验 `spec_sha256` 并验证其他新增字段的格式，但不运行 Harbor 就无法重新推导检查及证据记录。SHA-256 是摘要而非签名：通过 `verify-pack` 不能证明数据集由谁发布，也不能证明运行过审计。

内容哈希是对任务文件按 POSIX 相对路径排序后计算的 SHA-256。每个文件的 UTF-8 路径和文件字节分别以其长度作为前缀，长度使用 8 字节大端整数表示。摘要使用小写十六进制。比较检查报告中的 `package.content_hash` 和清单条目，可以确认两者描述的是相同的文件内容。哈希不包含权限、空目录、镜像、运行时或网络配置。打包时会检查快照的权限和内容是否在检查期间发生变化。

</details>

## CI

在 `tasks/` 中包含任务的仓库可以调用可复用工作流。将两个 `<ref>` 值都替换为本仓库的同一个提交 SHA 或标签：

```yaml
jobs:
  honestenv:
    permissions:
      contents: read
      pull-requests: write
    uses: EZfan/honestenv/.github/workflows/honestenv-check.yml@<ref>
    with:
      honestenv-ref: <ref>
```

工作流会检出调用方的仓库和指定的 honestenv ref。其 `test` 作业安装 honestenv，并对所有随附任务运行静态门禁。若还要运行调用方的测试，将可选输入 `test-command` 设为 shell 命令，例如 `python -m unittest discover -s tests -v`。其 `runtime` 作业运行官方 Harbor Docker 门禁。在拉取请求中，工作流以基础 SHA 确定合并基点，并检查此后发生的更改：随附的 `tasks/<name>/` 下的更改会选择该任务；`src/`、`pyproject.toml`、`.github/workflows/` 或 `.github/actions/` 下的更改会选择所有任务。其他更改会跳过运行时门禁。推送到 main 时会运行所有任务。只有 `tasks/` 下包含 `task.toml` 的目录才是随附任务；金丝雀测试夹具不属于随附任务。

在拉取请求中，运行时作业会发布或更新一份 Markdown 检查报告，列出每个任务的 schema、lint、工厂和运行时结果。未更改任务的运行时结果标记为已跳过。该作业使用默认的 `GITHUB_TOKEN`；请向调用作业授予 `contents: read` 和 `pull-requests: write` 权限。来自 fork 的拉取请求可能收到只读令牌，因此检查报告评论可能无法发布。评论发布失败会产生警告，但不会改变任务检查结果。

可复用工作流的检查名为 `<caller-job> / test` 和 `<caller-job> / runtime`。若要保持检查名称严格为 `test` 和 `runtime`，可以在自己的作业中将这些 action 组合为步骤：

```yaml
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: EZfan/honestenv/.github/actions/test@<ref>
  runtime:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    permissions:
      contents: read
      pull-requests: write
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0
      - uses: EZfan/honestenv/.github/actions/runtime@<ref>
```

每个 `<ref>` 都应使用提交 SHA 或标签。runtime action 需要完整的 Git 历史记录来比较拉取请求的基础版本。本仓库在自己的 `test` 和 `runtime` 作业中使用这些复合 action。

Harbor 任务仓库使用根目录 `action.yml`（`uses: EZfan/honestenv@v1.1.0`）运行 `honestenv audit`。轨迹、RL 或工厂静态检查使用 `ci/action.yml`：

```yaml
- uses: EZfan/honestenv/ci@v1.1.0
  with:
    command: audit-traces
    target: rollouts/training.jsonl
    args: --format jsonl
    sarif-file: honestenv-traces.sarif.json
```

输入包括 `command`（`check`、`audit-traces` 或 `rl-gate`）、`target`、`args`、`python-version`、`honestenv-version`（留空或 `local` 则从检出安装）、`sarif-file`、`github-annotations`。输出：`exit-code`、`sarif-file`、`summary`。

## 工厂策略

工厂检查要求 Dockerfile 和 `environment.docker_image` 中的镜像使用摘要固定，要求显式分离的验证器、非 root 智能体用户以及受限的智能体网络策略。将 `environment.network_mode` 设为 `"no-network"`，或者使用非空的受限允许列表。智能体可以覆盖环境策略。Dockerfile 不得使用主机网络，测试材料不得从公共主机获取内容。检查会识别奖励脚本中明显的无条件奖励、失败退出、非确定性以及缺少对打包产物的检查。这些静态检查是启发式的，可能产生误报，包括注释中包含 `date` 的情况。通过这些检查并不能证明验证器正确。运行时门禁检查 oracle 和空智能体，而非所有可能的解答。

`tests/fixtures/bad_tasks/` 中故意设为无效的包用于验证工厂门禁会拒绝不合格任务。它们不属于随附的 `tasks/` 任务包。

Headroom Policy 要求显式设置有限的 `verifier.timeout_sec`，且至少为 15 秒。如果 `metadata.expected_oracle_runtime_sec` 是有限正数，超时时间还必须至少为该值的三倍。

详见[方法与结果技术报告](docs/technical-report.md)，其中汇总了任务清单、模型试验、工厂门禁和审计实测结果。

## 已知限制与路线图

<details>
<summary>已知限制与下一步计划</summary>

- 模型 trial（[模型试验结果](experiments/pilot-model-trials/)）和扩展到 100 题以上（[工厂质量卡](docs/factory-scale-quality-card.md)）已完成。多规则题包的 40 道题均已有逐题试验记录与准入判定，见[难度校准报告](docs/difficulty-calibration.md)，该报告还覆盖全部自带题和一个工厂抽样。多规则题包的难度标签仅由该协议赋予。
- OpenEnv 0.15.0 CLI 不加载第三方 grader 入口点；详见[预览文档](docs/factory-openenv-preview.md)。
- 探针和变异是确定性候选，并非对抗搜索；Docker 审计直接执行 Docker，不是 Harbor trial。
- 从测试提取字面量采用保守规则，可能无法生成候选。
- 需要联网安装依赖的验证器须显式指定 `--allow-network`。
- **HE-003：**静态启发式可能误报，例如注释中的 `date`；通过检查也不能证明验证器正确。
- `audit` 模式遇到无法追踪的委托评分流程或未知评分路径时会发出警告。

外部运行时审计默认运行 nop、产物探针和参考解答。`--adversarial deterministic` 增加需重放确认的探针；`--adversarial llm` 增加有界红队循环，其发现同样需要重放确认。

</details>

## 状态

0.1.1 包含静态与 Docker 运行时门禁、任务初始化、打包与验证、增量 CI 和十个任务；0.2.0 增加了案例记录、证据重放、验证器比较、审计层与确定性算子、[五题 SQL 试点](packs/vertical_sql_pilot/README.md)，并扩充静态启发式和扫描结果。该版本还增加了来自三个来源的 130 道工厂题、`honestenv trial`，以及 `freeze`、`verify-freeze` 和 `retract` 命令。0.3.0 增加了 40 道多规则工厂题、模型试验记录、难度研究、重复命令停止选项、兼容性矩阵与贡献指南，以及工厂门禁和验证器检查。

0.4.0 支持在 `honestenv check` 和 `honestenv audit` 中使用 `--profile audit`，追踪常见的 pytest、委托给 Python 脚本的评分流程和 RewardKit 奖励写入。

0.5.0 通过 Harbor 运行这些外部任务，分类试验结果，写出 Markdown 摘要，并提供可在 CI 中复用的 GitHub Action。

0.6.0 发布可选对抗审计（`--adversarial deterministic|llm`）、按正向 reward 优先分类的运行时 `plan_version` `"3"`，以及对公开 Terminal-Bench 任务真实 Docker 扫描所暴露问题的修复，包括 harness 作用域、证据脱敏、探针 shell 语义、import-hook 目标筛选与观测型 env-snapshot 处理。

0.7.0 增加 SARIF、`--changed-since` 增量扫描、并发目录审计与 reward-contract 静态检查。

**1.0.0** 增加离线 `audit-traces`、单题 `stress`、`check --oracle-variants` 与确定性 `rl-gate`。见 [CHANGELOG](CHANGELOG.md#100---2026-12-26)。

**1.1.0** 增加 mini-swe-agent 与 rollout JSONL 适配器及 `EZfan/honestenv/ci@v1`。见 [CHANGELOG](CHANGELOG.md#110---2026-12-26)。

## 许可证

[Apache-2.0](LICENSE)。

## 项目链接

[贡献指南](CONTRIBUTING.md) | [更新日志](CHANGELOG.md) | [安全](SECURITY.md) | [行为准则](CODE_OF_CONDUCT.md)

[实验证据索引](experiments/README.md)
