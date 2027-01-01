<p align="center">
  <a href="./README.md">English</a> |
  <a href="./README.ko.md">한국어</a> |
  <strong>日本語</strong> |
  <a href="./README.zh-CN.md">简体中文</a> |
  <a href="./README.es.md">Español</a> |
  <a href="./README.de.md">Deutsch</a> |
  <a href="./README.fr.md">Français</a>
</p>

# Test Failure Triage Agent

失敗したテストログを、失敗したテスト、ソース位置、推定原因、次に確認すべき事項を含むレポートに変換します。

[ライブデモを試す](https://homesweetlove.github.io/test-failure-triage-agent/play/) · [サンプル HTML レポート](docs/report-demo.html) · [トレースビューア](https://homesweetlove.github.io/test-failure-triage-agent/)

**バージョン 1.0.0。** 読み取り専用の分析結果は人が確認してください。本番利用は未検証です。Marketplace と PyPI への公開は準備中です。[オフラインテスト](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52178708519)と[モック Action のセルフテスト](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52178708370)は GitHub ホストのランナーで成功しました。[ローカルモデルのパイロット](docs/ADVICE.md)で任意の助言機能を実行しました。[PR コメントの作成と更新](docs/PR_COMMENT_VERIFICATION.md)は GitHub 上で成功しました。外部モデル呼び出しは未検証です。

## 30秒クイックスタート

このチェックアウトで Python 3.10 以降を使い、決定的な mock を無料で実行します。インストール、API キー、ネットワーク呼び出し、テスト実行は不要です。

```bash
python3 -m triage_agent analyze --log examples/pytest_failure.log --provider mock
```

合成 pytest ログをルールベースの mock で分析した<strong>実際の CLI 出力（抜粋）</strong>です。実際の LLM は実行しておらず、パッチも検証していません。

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

## 診断を維持したままモデル助言を追加する

既定の `direct` モードは従来の動作を維持します。すべての失敗に助言が必要な場合は `hybrid`、信頼度が低いか不明な診断の場合は `selective` を選びます。どちらのモードでも、モデルが失敗してもカテゴリと位置はパーサーが決定します。この例では、モデルがインストールされた稼働中の Ollama サーバーが必要です。

```bash
python3 -m triage_agent analyze --log examples/pytest_failure.log --mode hybrid --provider ollama --model llama3.2
```

Action も `mode` を受け付けます。JSON の `advice` フィールドは未検証として扱ってください。[使い方と CPU パイロット](docs/ADVICE.md)

## GitHub Actions

`permissions: {contents: read}` のジョブで、チェックアウトと依存関係のインストールの後に次のステップを追加します。明示的な Bash によりパイプライン失敗を検出できるため、`tee` がログを残しても pytest はジョブを失敗させられます。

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

使用前に、[action.yml](action.yml) を含む**レビュー済みの完全なコミット SHA に固定**してください。`@main` は移動するプレースホルダーです。[完全なワークフロー](examples/github-actions/usage.yml)を参照してください。

Action はログのみを分析します。最大 2 MiB の通常ファイルを指定してください。それより大きいログは分析をスキップし、空のレポートパスを返します。ジョブサマリーと一時的な Markdown および JSON ファイルを書き出します。`report-format` は `markdown`、`json`、`both`（既定、主ファイルは Markdown）を選びます。必要ならジョブ終了前に `steps.triage.outputs.report-path` を保存してください。`verified` は常に `false` です。成功したログは `category=none` になります。エントリポイントは分析エラーを、終了コード 0、`category=unknown`、空になり得るパスで処理します。

既定の `timeout-minutes` は 5 です。インターバルタイマーがない場合、制限されるのはプロバイダー要求のみです。外部の `max-cost-usd` を使う場合は、`TRIAGE_PRICES_USD_PER_MILLION` に入力と出力の 100 万トークンあたり USD 単価をカンマ区切りで設定してください。推定と応答後の確認では、支出上限を保証できません。

## CLI

コンソールコマンドとトレース付きエージェントを使うには、仮想環境でソースからインストールします。`python -m triage_agent` も同じ引数を受け付けます。

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
triage-agent analyze --log examples/pytest_failure.log --format json
triage-agent analyze --log examples/pytest_failure.log --format html --out report.html
```

`analyze` は既定で Markdown を出力します。成功ログとして認識された場合、JSON は `null` です。終了コード 0 は、失敗したテストであってもレポートが生成されたことを意味します。処理された入力エラーまたはプロバイダーエラーは 1 を返します。

トレース付きエージェントでは、対象プロジェクトの依存関係をインストールし、完全な pytest ログと書き込み可能な出力ディレクトリを渡します。最初のコマンドは実行を無効のままにします。2 番目のコマンドは**サンドボックスなしで信頼できるコードと提案された変更を実行**します。資格情報のない使い捨てで隔離されたホストを使ってください。

```bash
unset SENTRY_DSN
triage-agent --repo ./my-project --log ./pytest.log --out ./local-results
triage-agent --repo ./my-project --log ./pytest.log --out ./local-results --trusted-local --max-fix-attempts 3
```

Linux では、`triage-agent --demo` に `--bwrap` を追加するか、`--trusted-local` の代わりに指定します。各 pytest 実行には bubblewrap、分離されたネットワークおよびプロセス名前空間、一時的なプロジェクトコピーが必要です。セットアップに失敗すると検証は停止します。使い捨てホストで信頼できるコードを使ってください。[制限](SECURITY.md)を参照してください。


`result_fixed.json` と `spans_fixed.jsonl` を確認してください。単一のエージェント実行は、検証済みの修正なら 0、分析のみを含むそれ以外は 1 を返します。検証には、サマリー内の失敗 pytest ID が 1 つであること、新しいベースラインでそれが再現されること、そのテストの焦点を絞った実行と全スイート実行が明示的に成功すること、以前の成功を維持した全実行が成功することが必要です。変更は一時コピーにのみ残ります。

## プロバイダー

`analyze` では `--provider` と任意の `--model` を、Action では `provider` と `model` 入力を使います。エンドツーエンドで実行したのは mock のみです。他のアダプターは模擬応答でテストしました。

| プロバイダー | 環境 | 外部オプトイン |
|---|---|---|
| `mock` | なし | オフラインルール |
| `openai` | `OPENAI_API_KEY` | 必須 |
| `anthropic` | `ANTHROPIC_API_KEY` | 必須 |
| `gemini` | `GEMINI_API_KEY` または `GOOGLE_API_KEY` | 必須 |
| `ollama` | `OLLAMA_BASE_URL` (既定 `http://localhost:11434`) | ループバック外 |
| `openai-compatible` | `LLM_BASE_URL` (既定 `http://localhost:8080/v1`)、任意の `LLM_API_KEY` | ループバック外 |

ホストから出る可能性のある内容を確認したあとにのみ `TRIAGE_ALLOW_EXTERNAL=1` を設定してください。ローカル例外は `localhost`、`127.0.0.1`、`[::1]` です。トレース付きエージェントは別途 `--llm mock` または `--llm openai` と `OPENAI_BASE_URL`、`OPENAI_MODEL`、`OPENAI_API_KEY` を受け付けます。リモート要求には引き続きオプトインが必要です。

## ログ形式とカテゴリ

サンプルログは pytest、unittest、Jest、Vitest、cargo test、go test をカバーします。ローカル検証パスがあるのは pytest のみです。[Linux CI](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52179769864) は、意図的に失敗する小さく依存関係のない Rust と Go プロジェクトを実行します。[これらのテスト](tests/test_native_logs.py)は、解析されたフレームワーク、テスト名、ファイル、行を確認します。エージェント自体は Rust や Go のテストを実行しません。

- `assertion_failure`, `type_mismatch`, `null_reference`, `index_error`
- `dependency_error`, `import_error`, `timeout`, `configuration_error`
- `resource_exhaustion`, `flaky_test`, `compilation_error`, `environment_mismatch`
- `unknown`

## ベンチマーク

[3 モデルの CPU 比較](experiments/cpu_advice/README.md) · パーサーと Qwen2.5 1.5B は、それぞれ 10/15 件を正しく分類しました。1.5B モデルは、新しい Python フィクスチャ 6/10 件、以前使った公開ログ 0/5 件で有用な原因と確認事項を出しました。これらは探索的な単一レビュアーの結果です。

[対応する Python チェック](docs/PYTHON_CONTROLS.md)は、成功実行 50 件と意図的な失敗実行 50 件を実施します。これらの生成対照は、カテゴリ精度とは別に失敗検出を測定します。

精度は、**ルールベース分類器**がラベル付き失敗カテゴリと一致した頻度です。上記の別のモデル比較は異なる入力を使います。mock はスクリプト化された応答を使います。

### 元の実ログ · 105 件

[過去のエラー分析](benchmark_real/ERROR_ANALYSIS.md)では、全体の**ルールベース精度 83.8%（88/105）**、dev で 90.6%（48/53）、ホールドアウト eval で 76.9%（40/52）を記録しています。分割間でリポジトリは共有されていません。ルール変更に使ったのは dev のみです。これらの選別された GitHub イシュー抜粋には `environment_mismatch` の事例も成功ログもないため、成功実行での誤警報は測定できません。

### 公開配布サブセット · 実ログ 93 件

[2026-12-28 のライセンス監査](benchmark_real/README.md)では、メタデータとラベルを残しつつ 12 件のログ抜粋を削除しました。[元のサブセット結果](benchmark_real/RESULTS.md)は<strong>ルールベース精度 86.0%（80/93）</strong>を示します。スクリプト化された mock を加えても同じスコアでした。**ケース構成と分母が変わったため、スコアは直接比較できません。** この 93 件のログだけを評価するには、オフラインで `python3 benchmark_real/evaluate.py` を実行します。

### 公開イシューパネル · 追加 200 件

[フィールド再生](benchmark_real/field/README.md)は新しいリポジトリ 200 件を対象とします。ルールはパーサー修正の前後とも、暫定 AI ラベルと **171/200（85.5%）** 一致しました。このパネルではメタデータと予測のみを配布します。パッチ適用後に以前のセットを再生すると **81/93** と **31/35** でした。

[フォローアップ](benchmark_real/field/README.md) · 170 → 178/199（再利用）、42 → 43/50（新規）。

### 独立ホールドアウト holdout2 · 実ログ 35 件

[Holdout2](benchmark_real/holdout2/README.md)は、寛容なライセンスのリポジトリの 2019–2021 年のイシューを使い、元のセットとリポジトリもイシュー URL も共有しません。このセットでチューニングせずに評価したルールは **88.6%（31/35）** でした。具体的なカテゴリを誤って割り当てた割合は **11.4%（4/35）**（confident-wrong）です。サンプルは小さく、`resource_exhaustion`、`configuration_error`、`environment_mismatch` の事例は 0 件です。

### 別の合成ベンチマーク · ログ 54 件

[合成結果の全体](benchmark/RESULTS.md)は、各分割で失敗 26 件と成功 1 件をカバーします。ルールのみ、およびルールとスクリプト化された mock は、dev と eval の両方で失敗の **96.2%（25/26）** を正しく分類しました。mock が検証したサンプルパッチは 1 件だけで、一般的な修正率を推定するには少なすぎます。

`python scripts/run_benchmark.py --trusted-local` は同梱の Python サンプルを実行します。分析のみの場合はフラグを省略します。

### 実際の LLM ベンチマークの実行

既定のドライランは推定を表示し、何も送信しません。

```bash
python -m triage_agent.benchmark_llm --provider gemini   # or --provider ollama
TRIAGE_ALLOW_EXTERNAL=1 GEMINI_API_KEY=... python -m triage_agent.benchmark_llm --provider gemini --yes
python -m triage_agent.benchmark_llm --provider ollama --yes   # local, default llama3.2
```

実行には `--yes` が必要です。外部呼び出しには `TRIAGE_ALLOW_EXTERNAL=1` も必要で、リモート Ollama にはさらに `--allow-remote-ollama` が必要です。ランナーの既定は、言語で層化した eval ケース 20 件です。Gemini モデルは許可リストにありますが、課金プロジェクトでは料金が発生する場合があります。[制限と出力ファイル](benchmark_real/README.md#real-llm-benchmark)を参照してください。

## アーキテクチャ

```mermaid
flowchart LR
    Log[Log] --> CLI[analyze / Action]
    CLI --> P{Provider}
    P --> M[Mock rules and parsers]
    P --> L[Model adapter]
    M --> R[読み取り専用レポート]
    L --> R
    Log --> A[Traced agent]
    A --> T[Log and source tools]
    A --> B[MockLLM or OpenAI-compatible]
    A --> V{信頼できるローカル実行?}
    V -->|Yes| X[一時コピーと pytest]
    V -->|No| Y[分析のみ]
    A --> S[ローカル Sentry スパン]
    S -->|SENTRY_DSN| C[Sentry project]
```

## セキュリティモデル

- `contents: read` を維持し、永続化されたチェックアウト資格情報を無効にしてください。フォーク PR にシークレットや書き込みトークンを公開しないでください。任意の `pr-comment: 'true'` には `pull-requests: write` と GitHub CLI が必要です。同一リポジトリの PR で更新可能なコメント 1 件を対象とし、フォークはスキップします。
- ログ、モデル出力、提案された差分は信頼できないものとして扱ってください。埋め込まれた指示を実行しないでください。マスキングはベストエフォートです。共有前にレポート、サマリー、トレース、アーティファクトを確認してください。外部モデルはログとプロンプトを受け取る可能性があり、エージェントモードでは選択されたソースも受け取る可能性があります。
- `--trusted-local` と `--demo` はサンドボックスなしの pytest を許可します。一時コピー、パッチ検査、環境変数の許可リスト、pytest プラグインの自動読み込み無効化では、ファイルシステムやネットワークは隔離されません。サンドボックスバイナリの検出は情報提供のみです。[Security](SECURITY.md)を参照してください。

## 制限事項

カスタムレポーター、切り詰められたログ、複数の失敗は検証を妨げることがあります。mock の修正はサンプルのスカラーインデックスエラーを対象とします。パッチガードはテスト編集を拒否し、有効なソース編集も拒否する場合があります。テストの成功だけでは意味的な正しさを証明できません。wheel ではエージェント実行にプロジェクトとログのパスを明示する必要があります。デモはチェックアウトを使ってください。

## ツールの選び方

| ツールの種類 | 一般的な焦点 | このプロジェクトの範囲 |
|---|---|---|
| CI ログ要約ツール | 広範なビルド出力を要約する | 1 つのログからテスト ID、位置、根拠を抽出する |
| フレーキーテスト検出器 | 複数実行の結果を比較する | 発生頻度を推定せず、1 つのログの手がかりを示す |
| SWE エージェント | 複数タスクにわたってリポジトリを探索し変更する | 使い捨ての pytest コピーで限定的な行置換を確認する |

## Sentry AI Agent Tracing

編集可能なチェックアウトから、意図的なパスバグと修正済みエージェントを比較します。このデモは**同梱サンプルを実行**し、バグあり実行は未検証のまま、修正済み実行は検証されることを期待します。

```bash
unset SENTRY_DSN
triage-agent --demo --out ./local-results
```

バグありエージェントは、同じ欠落した CI パスを 3 回再試行します。修正済みエージェントは、リポジトリ内に存在する最長の接尾辞を対応付けます。会話 ID（`triage-buggy`、`triage-fixed`）で `spans_buggy.jsonl` と `spans_fixed.jsonl` を比較してください。

```text
triage.run
└── gen_ai.invoke_agent
    ├── gen_ai.chat
    ├── gen_ai.execute_tool
    └── triage.verify
```

SDK はスパンをローカルに記録します。`SENTRY_DSN` を設定すると、モデルのオプトインとは独立してエンベロープを Sentry にも転送します。実行を区別するには `SENTRY_ENVIRONMENT` を設定してください。`error.type`、`triage.retry_of_failed_call`、`triage.verified`、`triage.token_source` を確認してください。mock のトークン数は文字数を 4 で割った推定値です。

[過去のビューア](https://homesweetlove.github.io/test-failure-triage-agent/)は、完全なメッセージと 7 回実行の中央値を含む合成 v0.1 キャプチャを使います。これらは現在の検証器より前のものです。過去の 2 件の Sentry Cloud トレースは SDK 3.1.0、環境 `demo-clean`、mock モデルを使いました。

| 実行 | トレース ID | チャット呼び出し | ツール呼び出し | ツールエラー |
|---|---|---:|---:|---:|
| buggy | `179e5677c7fe43f6a188af9c1c8d3767` | 7 | 6 | 4 |
| fixed | `a84fba3b1a724e0bb5a70b57e84cf33a` | 5 | 4 | 0 |

## 貢献

[貢献ガイド](CONTRIBUTING.md) · [最初のイシュー](docs/GOOD_FIRST_ISSUES.md) · [変更履歴](CHANGELOG.md) · [Marketplace チェックリスト](docs/MARKETPLACE.md) · [PyPI チェックリスト](docs/PYPI.md)

## ライセンス

[Apache-2.0](LICENSE)
