<p align="center">
  <a href="./README.md">English</a> |
  <strong>한국어</strong> |
  <a href="./README.ja.md">日本語</a> |
  <a href="./README.zh-CN.md">简体中文</a> |
  <a href="./README.es.md">Español</a> |
  <a href="./README.de.md">Deutsch</a> |
  <a href="./README.fr.md">Français</a>
</p>

# Test Failure Triage Agent

테스트 로그에서 실패한 테스트와 소스 위치, 추정 원인, 다음 확인 사항을 정리해 보고서로 만듭니다.

[웹 데모 사용하기](https://homesweetlove.github.io/test-failure-triage-agent/play/) · [English](README.md) · [HTML 보고서 예시](docs/report-demo.html) · [트레이스 뷰어](https://homesweetlove.github.io/test-failure-triage-agent/)

**버전 1.0.0.** 분석 결과는 직접 검토하세요. 운영 환경에서의 사용은 아직 검증하지 않았습니다. Marketplace와 PyPI 게시는 준비 중입니다. [오프라인 테스트](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52178708519)와 [모의 Action 테스트](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52178708370)를 통과했습니다. [로컬 모델 실험](docs/ADVICE.md)으로 조언 기능을 확인했습니다. GitHub에서 [PR 댓글 생성과 수정](docs/PR_COMMENT_VERIFICATION.md)을 확인했습니다. 외부 모델 API는 미검증 상태입니다.

## 30초 빠른 시작

저장소 루트에서 Python 3.10 이상으로 실행하세요. 규칙 기반 모의 분석은 무료이며 별도 설치, API 키, 네트워크 연결, 테스트 실행이 필요 없습니다.

```bash
python3 -m triage_agent analyze --log examples/pytest_failure.log --provider mock
```

**실제 CLI 출력 발췌** · 합성 pytest 로그를 규칙 기반 mock으로 분석했습니다. 실제 LLM 호출이나 패치 검증은 하지 않았습니다.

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

## 파서 판정을 유지하면서 모델 조언 받기

기존 동작은 기본값인 `direct`로 유지합니다. `hybrid`는 실패 로그마다 모델에 설명을 요청하고, `selective`는 신뢰도가 낮거나 오류 유형이 불명확할 때만 요청합니다. 두 모드 모두 오류 유형과 소스 위치를 파서가 결정합니다. 모델 호출이 실패하면 파서 결과를 유지합니다. 아래 예시는 Ollama와 설치된 로컬 모델이 필요합니다.

```bash
python3 -m triage_agent analyze --log examples/pytest_failure.log --mode hybrid --provider ollama --model llama3.2
```

GitHub Action에서도 `mode`를 설정할 수 있습니다. JSON의 `advice`는 검증 전 제안입니다. [실행 방법과 CPU 실험 결과](docs/ADVICE.md)

## GitHub Actions

`permissions: {contents: read}`를 지정한 작업에서 체크아웃과 의존성 설치 후 다음 단계를 추가하세요. Bash를 명시하면 `tee`로 로그를 저장하면서 pytest의 실패 상태도 유지할 수 있습니다.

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

`@main`은 예시용이며 가리키는 커밋이 바뀝니다. 사용 전에 [action.yml](action.yml)을 포함한 **검토된 커밋의 전체 SHA로 고정하세요**. [전체 워크플로 예시](examples/github-actions/usage.yml)도 참고하세요.

액션은 로그만 분석하고 작업 요약과 임시 Markdown 및 JSON 파일을 만듭니다. `report-format`은 `markdown`, `json`, `both` 중 선택합니다. 기본값인 `both`의 대표 파일은 Markdown입니다. 보관하려면 작업이 끝나기 전에 `steps.triage.outputs.report-path`의 파일을 저장하세요. `verified`는 항상 `false`이고 통과한 로그는 `category=none`입니다. 분석 오류 시 진입 스크립트는 종료 코드 0과 `category=unknown`을 반환하며 경로가 비어 있을 수 있습니다.

로그는 2 MiB 이하의 일반 파일이어야 합니다. 이 크기를 초과하면 분석을 건너뛰고 빈 보고서 경로를 반환합니다.

`timeout-minutes` 기본값은 5입니다. 인터벌 타이머가 없으면 제공자 요청에만 제한이 적용됩니다. 외부 호출에 `max-cost-usd`를 쓰려면 `TRIAGE_PRICES_USD_PER_MILLION`에 토큰 백만 개당 입력 및 출력 단가(USD)를 쉼표로 구분해 지정하세요. 사전 추정과 응답 후 검사만으로 비용 상한을 보장할 수 없습니다.

## CLI

가상 환경에서 소스를 설치하면 콘솔 명령과 트레이싱 에이전트를 사용할 수 있습니다. `python -m triage_agent`도 같은 인자를 받습니다.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
triage-agent analyze --log examples/pytest_failure.log --format json
triage-agent analyze --log examples/pytest_failure.log --format html --out report.html
```

`analyze`는 기본적으로 Markdown을 출력합니다. 통과한 로그로 인식하면 JSON 결과는 `null`입니다. 테스트 실패가 있어도 보고서를 만들면 종료 코드는 0이며 처리된 입력 오류나 제공자 오류는 1입니다.

에이전트를 실행하려면 대상 프로젝트의 의존성을 설치하고 전체 pytest 로그와 쓰기 가능한 출력 경로를 지정하세요. 첫 명령은 분석만 수행합니다. 두 번째 명령은 **샌드박스 없이 프로젝트 코드와 제안된 변경 사항을 실행**합니다. 신뢰할 수 있는 코드만 자격 증명이 없는 격리된 일회용 환경에서 실행하세요.

```bash
unset SENTRY_DSN
triage-agent --repo ./my-project --log ./pytest.log --out ./local-results
triage-agent --repo ./my-project --log ./pytest.log --out ./local-results --trusted-local --max-fix-attempts 3
```

Linux에서 `triage-agent --demo --bwrap`을 실행하거나 `--trusted-local` 대신 `--bwrap`을 지정하면 임시 복사본에서 네트워크와 프로세스를 격리해 pytest를 실행합니다. 격리 설정에 실패하면 검증을 중단합니다. [보안 한계](SECURITY.md)를 확인하고 일회용 환경에서 신뢰하는 코드만 실행하세요.


`result_fixed.json`과 `spans_fixed.jsonl`을 확인하세요. 단일 실행은 수정이 검증되면 0, 분석 전용 등 그 외에는 1을 반환합니다. pytest 요약에 실패한 테스트 ID가 하나여야 하며 원본에서 실패가 재현되어야 합니다. 수정 후 해당 테스트가 개별 및 전체 실행에서 명시적으로 통과하고, 기존 통과 항목을 유지한 채 전체 테스트가 성공해야 합니다. 수정은 임시 복사본에만 적용합니다.

## 모델 제공자

`analyze`에서는 `--provider`와 선택 사항인 `--model`을, 액션에서는 `provider`와 `model`을 사용하세요. 전체 흐름을 검증한 제공자는 mock뿐입니다. 나머지 어댑터는 모의 응답으로 테스트했습니다.

| 제공자 | 환경 변수 | 외부 전송 동의 |
|---|---|---|
| `mock` | 없음 | 오프라인 규칙 |
| `openai` | `OPENAI_API_KEY` | 필수 |
| `anthropic` | `ANTHROPIC_API_KEY` | 필수 |
| `gemini` | `GEMINI_API_KEY` 또는 `GOOGLE_API_KEY` | 필수 |
| `ollama` | `OLLAMA_BASE_URL` (기본값 `http://localhost:11434`) | 루프백 외부 |
| `openai-compatible` | `LLM_BASE_URL` (기본값 `http://localhost:8080/v1`), 선택 사항 `LLM_API_KEY` | 루프백 외부 |

전송할 내용을 검토한 뒤에만 `TRIAGE_ALLOW_EXTERNAL=1`을 설정하세요. 로컬 예외는 `localhost`, `127.0.0.1`, `[::1]`입니다. 트레이싱 에이전트는 별도로 `--llm mock` 또는 `--llm openai`와 `OPENAI_BASE_URL`, `OPENAI_MODEL`, `OPENAI_API_KEY`를 사용합니다. 원격 요청에는 동일하게 동의가 필요합니다.

## 로그 형식과 분류

pytest, unittest, Jest, Vitest, cargo test, go test 예제 로그로 분석을 테스트했습니다. 로컬 수정 검증은 pytest만 지원합니다. [Linux CI](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52179769864)에서는 외부 의존성이 없는 Rust와 Go 예제를 실행해 의도적으로 테스트를 실패시킵니다. [회귀 테스트](tests/test_native_logs.py)로 로그에서 프레임워크, 테스트 이름, 파일과 줄 번호를 정확히 추출하는지 확인합니다. 에이전트 자체는 Rust와 Go 테스트를 실행하지 않습니다.

- `assertion_failure`, `type_mismatch`, `null_reference`, `index_error`
- `dependency_error`, `import_error`, `timeout`, `configuration_error`
- `resource_exhaustion`, `flaky_test`, `compilation_error`, `environment_mismatch`
- `unknown`

## 벤치마크

[CPU에서 소형 모델 3종을 비교](experiments/cpu_advice/README.md)했습니다. 자체 파서와 Qwen2.5 1.5B는 각각 15건 중 10건의 오류 유형을 맞혔습니다. AI 평가자 한 명이 원인 설명과 다음 조치를 모두 적절하다고 판단한 1.5B 응답은 새 Python 예제 10건 중 6건, 기존 공개 로그 5건 중 0건이었습니다.

[Python 대조 실험](docs/PYTHON_CONTROLS.md)에서는 정상 실행 50건과 의도적으로 실패시킨 50건을 비교했습니다. 생성한 예제로 실패 감지 여부를 확인했으며 오류 유형 분류 정확도와는 별도로 집계했습니다.

아래 정확도는 **규칙 기반 분류기**가 정답 범주와 일치한 비율입니다. 위의 모델 비교 실험과는 평가 자료가 다릅니다. mock은 정해진 규칙에 따라 응답합니다.

### 원본 실제 로그 105건

[원본 오류 분석](benchmark_real/ERROR_ANALYSIS.md)에서 규칙 기반 정확도는 <strong>83.8% (88/105)</strong>였습니다. 개발용은 90.6% (48/53), 별도로 보관한 평가용은 76.9% (40/52)였습니다. 저장소 단위로 두 집합을 나누고 규칙 조정에는 개발용만 사용했습니다. 공개 이슈에서 선별한 실패 로그라 통과 로그의 오탐률은 알 수 없습니다. `environment_mismatch` 사례도 없습니다.

### 공개 배포용 실제 로그 93건

[2026-12-28 라이선스 검토](benchmark_real/README.md)에서 12건은 로그 본문을 제외하고 메타데이터와 정답만 남겼습니다. [현재 결과](benchmark_real/RESULTS.md)에서 규칙 기반 정확도는 <strong>86.0% (80/93)</strong>였습니다. 규칙에 mock을 추가해도 정확도는 같았습니다. **평가 대상과 분모가 달라 원본과 직접 비교할 수 없습니다.** `python3 benchmark_real/evaluate.py`는 본문이 있는 93건만 오프라인에서 평가합니다.

### 공개 이슈 200건 추가 평가

[추가 평가](benchmark_real/field/README.md)에서 기존 표본과 겹치지 않는 저장소 200곳의 이슈를 분석했습니다. 규칙 파서와 AI가 임시로 붙인 분류의 일치율은 수정 전후 모두 <strong>171/200(85.5%)</strong>였습니다. 이 표본은 출처·해시·분류 결과만 배포합니다. 수정 후 기존 두 표본의 일치 건수는 각각 **81/93**, **31/35**였습니다.

[후속 평가](benchmark_real/field/README.md)에서 기존 199건은 170건에서 178건으로, 새 50건은 42건에서 43건으로 일치 건수가 늘었습니다.

### 독립 평가용 실제 로그 35건 (holdout2)

[holdout2](benchmark_real/holdout2/README.md)는 허용적 라이선스를 적용한 저장소의 2019–2021년 이슈에서 수집했습니다. 원본과 겹치는 저장소나 이슈 URL은 없습니다. 이 자료로 조정하지 않은 규칙의 정확도는 <strong>88.6% (31/35)</strong>였고, 구체적인 범주를 잘못 지정한 비율은 <strong>11.4% (4/35)</strong>였습니다. 표본이 작고 `resource_exhaustion`, `configuration_error`, `environment_mismatch`는 각각 0건입니다.

### 별도 합성 로그 54건

[합성 로그 결과](benchmark/RESULTS.md)에서 개발용과 평가용은 각각 실패 26건과 통과 1건입니다. 규칙만 사용하거나 mock을 추가한 경우 모두 각 집합에서 실패 범주 정확도가 <strong>96.2% (25/26)</strong>였습니다. mock으로 패치를 검증한 예제는 1건뿐이므로 일반적인 수정 성공률은 알 수 없습니다.

`python scripts/run_benchmark.py --trusted-local`은 포함된 Python 예제를 실행합니다. 분석만 하려면 플래그를 빼세요.

### 실제 LLM 벤치마크 실행 방법

기본값은 예상치만 출력하고 아무것도 전송하지 않는 모의 실행(dry run)입니다.

```bash
python -m triage_agent.benchmark_llm --provider gemini   # 또는 --provider ollama
TRIAGE_ALLOW_EXTERNAL=1 GEMINI_API_KEY=... python -m triage_agent.benchmark_llm --provider gemini --yes
python -m triage_agent.benchmark_llm --provider ollama --yes   # 로컬, 기본 llama3.2
```

실행하려면 `--yes`가 필요합니다. 외부 호출에는 `TRIAGE_ALLOW_EXTERNAL=1`도 필요하며 원격 Ollama에는 `--allow-remote-ollama`를 추가해야 합니다. 기본 평가 대상은 언어별로 고른 20건입니다. Gemini는 허용 목록에 있는 모델만 사용하며 결제 설정에 따라 비용이 발생할 수 있습니다. [실행 한도와 결과 파일](benchmark_real/README.md#real-llm-benchmark)을 확인하세요.

## 아키텍처

```mermaid
flowchart LR
    Log[Log] --> CLI[analyze / Action]
    CLI --> P{Provider}
    P --> M[Mock rules and parsers]
    P --> L[Model adapter]
    M --> R[읽기 전용 보고서]
    L --> R
    Log --> A[Traced agent]
    A --> T[Log and source tools]
    A --> B[MockLLM or OpenAI-compatible]
    A --> V{로컬 실행 허용?}
    V -->|Yes| X[임시 복사본에서 pytest 실행]
    V -->|No| Y[분석 전용]
    A --> S[로컬 Sentry 스팬]
    S -->|SENTRY_DSN| C[Sentry project]
```

## 보안 모델

- 기본 권한은 `contents: read`로 유지하고 체크아웃 자격 증명을 저장하지 마세요. 포크 PR에 시크릿이나 쓰기 토큰을 노출하지 마세요. `pr-comment: 'true'`는 `pull-requests: write`와 GitHub CLI가 필요합니다. 같은 저장소의 PR에서 댓글 한 개를 갱신하며 포크는 건너뜁니다.
- 로그, 모델 출력, 제안된 변경 사항은 신뢰하지 마세요. 포함된 지시를 실행하지 마세요. 마스킹이 누락될 수 있으므로 공유 전에 보고서, 요약, 트레이스, 아티팩트를 검토하세요. 외부 모델에는 로그와 프롬프트가 전송될 수 있고 에이전트 모드에서는 소스 일부도 포함될 수 있습니다.
- `--trusted-local`과 `--demo`는 샌드박스 없이 pytest를 실행합니다. 임시 복사본, 패치 검사, 환경 변수 허용 목록, pytest 플러그인 자동 로딩 비활성화로는 파일 시스템과 네트워크를 격리할 수 없습니다. 샌드박스 도구 탐지는 진단용입니다. [보안 정책](SECURITY.md)을 참고하세요.

## 한계

사용자 정의 리포터, 잘린 로그, 여러 테스트의 동시 실패는 검증을 막을 수 있습니다. 모의 수정은 예시의 스칼라 인덱싱 오류에 한정됩니다. 패치 검사는 테스트 변경을 거부하며 유효한 소스 변경도 거부할 수 있습니다. 테스트 통과만으로 동작의 정확성을 보장할 수 없습니다. 휠로 설치한 에이전트에는 프로젝트와 로그 경로를 지정하세요. 데모는 소스 저장소에서 실행하세요.

## 도구 선택 기준

| 도구 유형 | 일반적인 목적 | 이 프로젝트의 범위 |
|---|---|---|
| CI 로그 요약 도구 | 전체 빌드 출력 요약 | 로그 한 건에서 테스트 ID, 위치, 근거 추출 |
| 간헐적 실패 탐지 도구 | 반복 실행 결과 비교 | 발생 빈도 추정 없이 단일 로그의 단서 표시 |
| 소프트웨어 엔지니어링 에이전트 | 다양한 작업을 위한 저장소 탐색과 수정 | 임시 복사본에서 제한된 행 교체를 pytest로 검사 |

## Sentry AI Agent Tracing

편집 가능 모드로 설치한 저장소에서 의도적인 경로 오류와 수정 결과를 비교하세요. 데모는 **포함된 예제를 실행**합니다. buggy는 검증에 실패하고 fixed는 통과해야 데모가 성공합니다.

```bash
unset SENTRY_DSN
triage-agent --demo --out ./local-results
```

buggy는 존재하지 않는 CI 경로를 세 번 재시도합니다. fixed는 경로 끝부분 중 저장소 안에 실제로 존재하는 가장 긴 경로를 찾습니다. 대화 ID(`triage-buggy`, `triage-fixed`)로 `spans_buggy.jsonl`과 `spans_fixed.jsonl`을 비교하세요.

```text
triage.run
└── gen_ai.invoke_agent
    ├── gen_ai.chat
    ├── gen_ai.execute_tool
    └── triage.verify
```

SDK는 스팬을 로컬에 기록합니다. `SENTRY_DSN`을 설정하면 모델 전송 동의와 별개로 Sentry에도 데이터를 보냅니다. `SENTRY_ENVIRONMENT`로 실행 환경을 구분하세요. `error.type`, `triage.retry_of_failed_call`, `triage.verified`, `triage.token_source`를 확인하세요. 모의 토큰 수는 문자 수를 4로 나눈 추정치입니다.

[기존 뷰어](https://homesweetlove.github.io/test-failure-triage-agent/)는 현재 검증 절차 도입 전인 v0.1의 합성 데이터 전체 메시지와 7회 실행 중앙값을 보여 줍니다. 아래 두 Sentry Cloud 트레이스는 SDK 3.1.0, `demo-clean` 환경, 모의 모델로 기록했습니다.

| 실행 | 트레이스 ID | 채팅 호출 | 도구 호출 | 도구 오류 |
|---|---|---:|---:|---:|
| buggy | `179e5677c7fe43f6a188af9c1c8d3767` | 7 | 6 | 4 |
| fixed | `a84fba3b1a724e0bb5a70b57e84cf33a` | 5 | 4 | 0 |

## 기여하기

[기여 안내](CONTRIBUTING.md) · [첫 기여 후보](docs/GOOD_FIRST_ISSUES.md) · [변경 기록](CHANGELOG.md) · [Marketplace 준비](docs/MARKETPLACE.md) · [PyPI 준비](docs/PYPI.md)

## 라이선스

[Apache-2.0](LICENSE)
