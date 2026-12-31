<p align="center">
  <a href="./README.md">English</a> |
  <a href="./README.ko.md">한국어</a> |
  <a href="./README.ja.md">日本語</a> |
  <strong>简体中文</strong> |
  <a href="./README.es.md">Español</a> |
  <a href="./README.de.md">Deutsch</a> |
  <a href="./README.fr.md">Français</a>
</p>

# Test Failure Triage Agent

将失败的测试日志整理成报告，包含失败的测试、源码位置、可能原因和下一步检查。

[试用在线演示](https://homesweetlove.github.io/test-failure-triage-agent/play/) · [示例 HTML 报告](docs/report-demo.html) · [追踪查看器](https://homesweetlove.github.io/test-failure-triage-agent/)

**版本 1.0.0。** 请对只读分析结果进行人工复核。生产环境使用尚未验证。Marketplace 和 PyPI 发布仍在准备中。[离线测试](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52178708519)和[模拟 Action 自测](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52178708370)已在 GitHub 托管运行器上通过。[本地模型试点](docs/ADVICE.md)验证了可选建议功能。[PR 评论的创建与更新](docs/PR_COMMENT_VERIFICATION.md)已在 GitHub 上通过。外部模型调用仍未验证。

## 30 秒快速开始

在此检出目录中使用 Python 3.10+，免费运行确定性 mock。无需安装、API 密钥、网络调用或执行测试。

```bash
python3 -m triage_agent analyze --log examples/pytest_failure.log --provider mock
```

使用基于规则的 mock 分析合成 pytest 日志得到的**实际 CLI 输出（节选）**。未运行真实 LLM，也未验证补丁。

```text
## Failed tests

    tests/test_calc.py::test_add

## File

    /home/runner/work/sample_repo/sample_repo/src/calc.py

## Line

    5

## Category

    type_mismatch

…

## Recommended fix

    Check the failing operation and the types supplied by its caller.

## Unified diff

    —

## Verified

    false
```

## 保留诊断并添加模型建议

默认的 `direct` 模式保持原有行为。需要对每次失败给出建议时选择 `hybrid`，仅在低置信度或未知诊断时选择 `selective`。在这两种模式下，即使模型失败，类别和位置仍由解析器决定。此示例需要正在运行且已安装该模型的 Ollama 服务器。

```bash
python3 -m triage_agent analyze --log examples/pytest_failure.log --mode hybrid --provider ollama --model llama3.2
```

Action 也接受 `mode`。请将 JSON 中的 `advice` 字段视为未验证。[用法与 CPU 试点](docs/ADVICE.md)

## GitHub Actions

在设置了 `permissions: {contents: read}` 的作业中，于检出和安装依赖之后添加以下步骤。显式使用 Bash 可启用管道失败检测，这样 `tee` 能保留日志，同时 pytest 仍可使作业失败。

```yaml
- name: Run tests
  id: tests
  shell: bash
  run: python -m pytest -q 2>&1 | tee pytest.log
- name: Explain failure
  if: failure() && steps.tests.outcome == 'failure'
  id: triage
  uses: homesweetlove/test-failure-triage-agent@main
  with:
    test-log: pytest.log
    provider: mock
    report-format: both
```

使用前请**固定到包含 [action.yml](action.yml) 的已审阅完整提交 SHA**。`@main` 是会移动的占位符。参见[完整工作流](examples/github-actions/usage.yml)。

该 Action 只分析日志。请提供不超过 2 MiB 的普通文件。更大的日志会跳过分析并返回空的报告路径。它会写入作业摘要以及临时 Markdown 和 JSON 文件。`report-format` 可选择 `markdown`、`json` 或 `both`（默认，以 Markdown 为主）。如有需要，请在作业结束前保存 `steps.triage.outputs.report-path`。`verified` 始终为 `false`。通过的日志会产生 `category=none`。入口脚本处理分析错误时返回 0，并给出 `category=unknown` 以及可能为空的路径。

默认 `timeout-minutes` 为 5。没有间隔定时器时，只有提供商请求会受到限制。若要对外部调用使用 `max-cost-usd`，请将 `TRIAGE_PRICES_USD_PER_MILLION` 设为以逗号分隔的每百万 token 输入和输出美元费率。估算和响应后的检查无法保证支出上限。

## CLI

在虚拟环境中从源码安装，以使用控制台命令和带追踪的智能体。`python -m triage_agent` 接受相同参数。

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
triage-agent analyze --log examples/pytest_failure.log --format json
triage-agent analyze --log examples/pytest_failure.log --format html --out report.html
```

`analyze` 默认输出 Markdown。被识别为通过的日志会产生 JSON `null`。退出码 0 表示已生成报告，即使测试失败也是如此。已处理的输入错误或提供商错误返回 1。

对于带追踪的智能体，请安装目标项目的依赖，并传入完整的 pytest 日志和可写的输出目录。第一条命令保持执行关闭。第二条命令会**在没有沙箱的情况下运行受信任代码和建议的更改**。请使用没有凭据的一次性隔离主机。

```bash
unset SENTRY_DSN
triage-agent --repo ./my-project --log ./pytest.log --out ./local-results
triage-agent --repo ./my-project --log ./pytest.log --out ./local-results --trusted-local --max-fix-attempts 3
```

在 Linux 上，可为 `triage-agent --demo` 添加 `--bwrap`，或用它替换 `--trusted-local`。每次 pytest 运行都需要 bubblewrap、独立的网络和进程命名空间，以及临时项目副本。设置失败会停止验证。请在一次性主机上使用受信任代码。参见[限制](SECURITY.md)。


请检查 `result_fixed.json` 和 `spans_fixed.jsonl`。单次智能体运行在修复得到验证时返回 0，否则（包括仅分析）返回 1。验证要求摘要中只有一个失败的 pytest ID、新的基线能复现该失败、该测试在聚焦运行和完整套件运行中都明确通过，以及一次成功的完整运行仍保留先前通过的测试。更改只保留在临时副本中。

## 提供商

对 `analyze` 使用 `--provider` 和可选的 `--model`，或使用 Action 的 `provider` 和 `model` 输入。只有 mock 完成了端到端演练。其他适配器使用模拟响应进行了测试。

| 提供商 | 环境 | 外部选择加入 |
|---|---|---|
| `mock` | 无 | 离线规则 |
| `openai` | `OPENAI_API_KEY` | 必需 |
| `anthropic` | `ANTHROPIC_API_KEY` | 必需 |
| `gemini` | `GEMINI_API_KEY` 或 `GOOGLE_API_KEY` | 必需 |
| `ollama` | `OLLAMA_BASE_URL` (默认 `http://localhost:11434`) | 回环地址之外 |
| `openai-compatible` | `LLM_BASE_URL` (默认 `http://localhost:8080/v1`)，可选 `LLM_API_KEY` | 回环地址之外 |

仅在审阅可能离开主机的内容之后，才设置 `TRIAGE_ALLOW_EXTERNAL=1`。本地例外是 `localhost`、`127.0.0.1` 和 `[::1]`。带追踪的智能体另外接受 `--llm mock` 或 `--llm openai`，以及 `OPENAI_BASE_URL`、`OPENAI_MODEL` 和 `OPENAI_API_KEY`。远程请求仍需选择加入。

## 日志格式与类别

示例日志覆盖 pytest、unittest、Jest、Vitest、cargo test 和 go test。只有 pytest 具有本地验证路径。[Linux CI](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52179769864) 运行会故意失败的小型、无依赖 Rust 和 Go 项目。[这些测试](tests/test_native_logs.py)检查解析出的框架、测试名称、文件和行号。智能体本身不会运行 Rust 或 Go 测试。

- `assertion_failure`, `type_mismatch`, `null_reference`, `index_error`
- `dependency_error`, `import_error`, `timeout`, `configuration_error`
- `resource_exhaustion`, `flaky_test`, `compilation_error`, `environment_mismatch`
- `unknown`

## 基准测试

[三模型 CPU 比较](experiments/cpu_advice/README.md) · 解析器和 Qwen2.5 1.5B 各自正确分类了 10/15 个案例。1.5B 模型在 6/10 个新的 Python 夹具和 0/5 个先前使用过的公开日志中给出了有用的原因和检查项。这些是探索性的单人评审结果。

[成对 Python 检查](docs/PYTHON_CONTROLS.md)执行 50 次通过运行和 50 次故意失败运行。这些生成的对照将失败检测与类别准确率分开测量。

准确率衡量**基于规则的分类器**与标注失败类别匹配的频率。上面单独的模型比较使用不同的输入。mock 使用脚本化响应。

### 原始真实日志 · 105 个案例

[历史错误分析](benchmark_real/ERROR_ANALYSIS.md)记录总体**基于规则的准确率为 83.8%（88/105）**，其中开发集为 90.6%（48/53），留出评估集为 76.9%（40/52）。两个划分没有共享仓库。只有开发集用于规则更改。这些精选的 GitHub issue 摘录不包含 `environment_mismatch` 案例或通过日志，因此无法测量通过运行上的误报。

### 公开分发子集 · 93 条真实日志

[2026-12-28 许可证审计](benchmark_real/README.md)删除了 12 条日志摘录，同时保留元数据和标签。[原始子集结果](benchmark_real/RESULTS.md)显示**基于规则的准确率为 86.0%（80/93）**。加入脚本化 mock 后得分相同。**案例构成和分母已变化，因此这些分数不能直接比较。** 在离线环境运行 `python3 benchmark_real/evaluate.py`，仅评估这 93 条日志。

### 公开 issue 面板 · 额外 200 个案例

[现场回放](benchmark_real/field/README.md)覆盖 200 个新仓库。解析器修复前后，规则与临时 AI 标签的匹配均为 **171/200（85.5%）**。该面板只分发元数据和预测。用补丁回放较早的集合得到 **81/93** 和 **31/35**。

[后续评估](benchmark_real/field/README.md) · 170 → 178/199（复用），42 → 43/50（新增）。

### 独立留出集 holdout2 · 35 条真实日志

[Holdout2](benchmark_real/holdout2/README.md)使用宽松许可证仓库中 2019–2021 年的 issue，与原始集合不共享仓库或 issue URL。未在此集合上调参的规则得分为 **88.6%（31/35）**。它们在 **11.4%（4/35）** 的案例中分配了错误的具体类别（confident-wrong）。样本量较小，且 `resource_exhaustion`、`configuration_error` 或 `environment_mismatch` 的案例均为 0。

### 单独的合成基准 · 54 条日志

[完整合成结果](benchmark/RESULTS.md)在每个划分中覆盖 26 次失败和 1 次通过。仅规则以及规则加脚本化 mock，在开发集和评估集上都正确分类了 **96.2%（25/26）** 的失败。mock 只验证了一个示例补丁，数量太少，无法估计一般修复率。

`python scripts/run_benchmark.py --trusted-local` 会执行捆绑的 Python 示例。若只做分析，请省略该标志。

### 运行真实 LLM 基准

默认的演练运行只打印估计值，不发送任何内容。

```bash
python -m triage_agent.benchmark_llm --provider gemini   # or --provider ollama
TRIAGE_ALLOW_EXTERNAL=1 GEMINI_API_KEY=... python -m triage_agent.benchmark_llm --provider gemini --yes
python -m triage_agent.benchmark_llm --provider ollama --yes   # local, default llama3.2
```

执行需要 `--yes`。外部调用还需要 `TRIAGE_ALLOW_EXTERNAL=1`，远程 Ollama 还需要 `--allow-remote-ollama`。运行器默认使用 20 个按语言分层的评估案例。Gemini 模型在允许列表中，但计费项目可能产生费用。参见[限制与输出文件](benchmark_real/README.md#real-llm-benchmark)。

## 架构

```mermaid
flowchart LR
    Log[Log] --> CLI[analyze / Action]
    CLI --> P{Provider}
    P --> M[Mock rules and parsers]
    P --> L[Model adapter]
    M --> R[只读报告]
    L --> R
    Log --> A[Traced agent]
    A --> T[Log and source tools]
    A --> B[MockLLM or OpenAI-compatible]
    A --> V{受信任的本地执行?}
    V -->|Yes| X[临时副本与 pytest]
    V -->|No| Y[仅分析]
    A --> S[本地 Sentry span]
    S -->|SENTRY_DSN| C[Sentry project]
```

## 安全模型

- 保持 `contents: read`，并禁用持久化的检出凭据。切勿向 fork PR 暴露密钥或写入令牌。可选的 `pr-comment: 'true'` 需要 `pull-requests: write` 和 GitHub CLI。它针对同一仓库 PR 上的一条可更新评论，并跳过 fork。
- 将日志、模型输出和建议的 diff 视为不可信。切勿执行其中嵌入的指令。掩码是尽力而为。分享前请审阅报告、摘要、追踪和产物。外部模型可能收到日志和提示，在智能体模式下还可能收到选定的源码。
- `--trusted-local` 和 `--demo` 允许无沙箱的 pytest。临时副本、补丁检查、环境变量允许列表以及禁用 pytest 插件自动加载，并不能隔离文件系统或网络。沙箱二进制检测仅供参考。参见 [Security](SECURITY.md)。

## 局限性

自定义报告器、截断的日志和多次失败可能阻止验证。mock 修复针对示例中的标量索引错误。补丁防护会拒绝测试编辑，也可能拒绝有效的源码编辑。测试通过不能证明语义正确。wheel 在智能体运行时需要显式的项目路径和日志路径。演示请使用检出目录。

## 如何选择工具

| 工具类别 | 典型关注点 | 本项目的范围 |
|---|---|---|
| CI 日志摘要工具 | 浓缩宽泛的构建输出 | 从一份日志中提取测试 ID、位置和证据 |
| 不稳定测试检测器 | 比较多次运行的结果 | 在一份日志中标出线索，不估计不稳定频率 |
| SWE 智能体 | 跨任务探索并修改仓库 | 在一次性 pytest 副本中检查有界的行替换 |

## Sentry AI Agent Tracing

在可编辑检出中，比较故意的路径错误与修正后的智能体。此演示会**执行捆绑示例**，并期望有缺陷的运行保持未验证，修正后的运行得到验证。

```bash
unset SENTRY_DSN
triage-agent --demo --out ./local-results
```

有缺陷的智能体会对同一缺失的 CI 路径重试三次。修正后的智能体会映射仓库内实际存在的最长后缀。请按会话 ID（`triage-buggy`、`triage-fixed`）比较 `spans_buggy.jsonl` 和 `spans_fixed.jsonl`。

```text
triage.run
└── gen_ai.invoke_agent
    ├── gen_ai.chat
    ├── gen_ai.execute_tool
    └── triage.verify
```

SDK 在本地捕获 span。设置 `SENTRY_DSN` 还会将信封转发到 Sentry，且与模型选择加入无关。设置 `SENTRY_ENVIRONMENT` 以区分运行。请检查 `error.type`、`triage.retry_of_failed_call`、`triage.verified` 和 `triage.token_source`。mock 的 token 计数按字符数除以四估算。

[历史查看器](https://homesweetlove.github.io/test-failure-triage-agent/)使用合成 v0.1 捕获，包含完整消息和七次运行的中位数。这些早于当前验证器。两条历史 Sentry Cloud 追踪使用了 SDK 3.1.0、环境 `demo-clean` 和 mock 模型。

| 运行 | 追踪 ID | 聊天调用 | 工具调用 | 工具错误 |
|---|---|---:|---:|---:|
| buggy | `179e5677c7fe43f6a188af9c1c8d3767` | 7 | 6 | 4 |
| fixed | `a84fba3b1a724e0bb5a70b57e84cf33a` | 5 | 4 | 0 |

## 贡献

[贡献指南](CONTRIBUTING.md) · [首个 issue](docs/GOOD_FIRST_ISSUES.md) · [更新日志](CHANGELOG.md) · [Marketplace 清单](docs/MARKETPLACE.md) · [PyPI 清单](docs/PYPI.md)

## 许可证

[Apache-2.0](LICENSE)
