<p align="center">
  <a href="./README.md">English</a> |
  <a href="./README.ko.md">한국어</a> |
  <a href="./README.ja.md">日本語</a> |
  <a href="./README.zh-CN.md">简体中文</a> |
  <a href="./README.es.md">Español</a> |
  <strong>Deutsch</strong> |
  <a href="./README.fr.md">Français</a>
</p>

# Test Failure Triage Agent

Wandelt ein fehlgeschlagenes Testprotokoll in einen Bericht mit dem fehlgeschlagenen Test, dem Quellort, der wahrscheinlichen Ursache und der nächsten Prüfung um.

[Live-Demo ausprobieren](https://homesweetlove.github.io/test-failure-triage-agent/play/) · [Beispiel-HTML-Bericht](docs/report-demo.html) · [Trace-Viewer](https://homesweetlove.github.io/test-failure-triage-agent/)

**Version 1.0.0.** Nutzen Sie die schreibgeschützte Analyse mit menschlicher Prüfung. Der Produktionseinsatz bleibt unverifiziert. Die Veröffentlichung im Marketplace und auf PyPI steht noch aus. [Offline-Tests](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52178708519) und der [Mock-Action-Selbsttest](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52178708370) sind auf GitHub-gehosteten Runnern bestanden. Ein [lokaler Modellpilot](docs/ADVICE.md) hat die optionale Beratung ausgeübt. [Erstellung und Aktualisierung von PR-Kommentaren](docs/PR_COMMENT_VERIFICATION.md) sind auf GitHub bestanden. Externe Modellaufrufe bleiben unverifiziert.

## 30-Sekunden-Schnellstart

Führen Sie aus diesem Checkout mit Python 3.10+ den deterministischen Mock kostenlos aus. Es sind keine Installation, kein API-Schlüssel, kein Netzwerkaufruf und keine Testausführung nötig.

```bash
python3 -m triage_agent analyze --log examples/pytest_failure.log --provider mock
```

**Tatsächliche CLI-Ausgabe (gekürzt)** aus einem synthetischen pytest-Protokoll mit dem regelbasierten Mock. Es lief kein echtes LLM, und es wurde kein Patch geprüft.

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

## Die Diagnose behalten und Modellberatung hinzufügen

Der Standardmodus `direct` behält das ursprüngliche Verhalten. Wählen Sie `hybrid` für Beratung bei jedem Fehler oder `selective` bei Diagnosen mit geringer Konfidenz oder unbekannter Kategorie. In beiden Modi bestimmt der Parser Kategorie und Ort, auch wenn das Modell fehlschlägt. Dieses Beispiel erfordert einen laufenden Ollama-Server mit installiertem Modell.

```bash
python3 -m triage_agent analyze --log examples/pytest_failure.log --mode hybrid --provider ollama --model llama3.2
```

Die Action akzeptiert ebenfalls `mode`. Behandeln Sie das JSON-Feld `advice` als unverifiziert. [Nutzung und CPU-Pilot](docs/ADVICE.md)

## GitHub Actions

Fügen Sie diese Schritte nach Checkout und Installation der Abhängigkeiten in einem Job mit `permissions: {contents: read}` hinzu. Explizites Bash aktiviert die Erkennung von Pipeline-Fehlern, sodass `tee` das Protokoll behält und pytest den Job weiterhin fehlschlagen lassen kann.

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

**Pinnen Sie vor der Nutzung einen geprüften vollständigen Commit-SHA**, der [action.yml](action.yml) enthält. `@main` ist ein beweglicher Platzhalter. Siehe den [vollständigen Workflow](examples/github-actions/usage.yml).

Die Action analysiert nur Protokolle. Geben Sie eine reguläre Datei bis 2 MiB an. Größere Protokolle überspringen die Analyse und geben einen leeren Berichtspfad zurück. Sie schreibt eine Job-Zusammenfassung sowie temporäre Markdown- und JSON-Dateien. `report-format` wählt `markdown`, `json` oder `both` (Standard, Markdown als primäre Datei). Speichern Sie `steps.triage.outputs.report-path` bei Bedarf, bevor der Job endet. `verified` ist immer `false`. Bestandene Protokolle ergeben `category=none`. Der Einstiegspunkt behandelt Analysefehler, indem er null mit `category=unknown` und einem möglicherweise leeren Pfad zurückgibt.

Der Standardwert von `timeout-minutes` ist 5. Ohne Intervalltimer sind nur Provider-Anfragen begrenzt. Setzen Sie für externes `max-cost-usd` `TRIAGE_PRICES_USD_PER_MILLION` auf kommagetrennte Eingabe- und Ausgabe-USD-Sätze pro Million Tokens. Schätzungen und Prüfungen nach einer Antwort können keine Ausgabenobergrenze garantieren.

## CLI

Installieren Sie aus dem Quellcode in einer virtuellen Umgebung für den Konsolenbefehl und den nachverfolgten Agenten. `python -m triage_agent` akzeptiert dieselben Argumente.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
triage-agent analyze --log examples/pytest_failure.log --format json
triage-agent analyze --log examples/pytest_failure.log --format html --out report.html
```

`analyze` gibt standardmäßig Markdown aus. Ein erkanntes bestandenes Protokoll erzeugt JSON `null`. Exit 0 bedeutet, dass der Bericht erzeugt wurde, auch bei einem fehlgeschlagenen Test. Behandelte Eingabe- oder Providerfehler geben 1 zurück.

Installieren Sie für den nachverfolgten Agenten die Abhängigkeiten des Zielprojekts und übergeben Sie ein vollständiges pytest-Protokoll sowie ein beschreibbares Ausgabeverzeichnis. Der erste Befehl lässt die Ausführung deaktiviert. Der zweite **führt vertrauenswürdigen Code und vorgeschlagene Änderungen ohne Sandbox aus**. Verwenden Sie einen wegwerfbaren, isolierten Host ohne Zugangsdaten.

```bash
unset SENTRY_DSN
triage-agent --repo ./my-project --log ./pytest.log --out ./local-results
triage-agent --repo ./my-project --log ./pytest.log --out ./local-results --trusted-local --max-fix-attempts 3
```

Fügen Sie unter Linux `--bwrap` zu `triage-agent --demo` hinzu oder ersetzen Sie `--trusted-local` dadurch. Jeder pytest-Lauf erfordert bubblewrap, getrennte Netzwerk- und Prozess-Namespaces und eine temporäre Projektkopie. Ein Setup-Fehler stoppt die Verifizierung. Verwenden Sie vertrauenswürdigen Code auf einem wegwerfbaren Host. Siehe [Grenzen](SECURITY.md).


Prüfen Sie `result_fixed.json` und `spans_fixed.jsonl`. Ein einzelner Agentenlauf gibt 0 für eine verifizierte Korrektur und sonst 1 zurück, einschließlich reiner Analyse. Die Verifizierung erfordert eine fehlgeschlagene pytest-ID in der Zusammenfassung, eine frische Baseline, die sie reproduziert, explizite Erfolge dieses Tests im fokussierten Lauf und in der gesamten Suite sowie einen erfolgreichen Gesamtlauf, der frühere Erfolge beibehält. Änderungen bleiben in temporären Kopien.

## Provider

Verwenden Sie `--provider` und optional `--model` mit `analyze` oder die Action-Eingaben `provider` und `model`. Nur der Mock wurde durchgängig ausgeübt. Andere Adapter wurden mit simulierten Antworten getestet.

| Provider | Umgebung | Externes Opt-in |
|---|---|---|
| `mock` | Keine | Offline-Regeln |
| `openai` | `OPENAI_API_KEY` | Erforderlich |
| `anthropic` | `ANTHROPIC_API_KEY` | Erforderlich |
| `gemini` | `GEMINI_API_KEY` oder `GOOGLE_API_KEY` | Erforderlich |
| `ollama` | `OLLAMA_BASE_URL` (Standard `http://localhost:11434`) | Außerhalb von Loopback |
| `openai-compatible` | `LLM_BASE_URL` (Standard `http://localhost:8080/v1`), optional `LLM_API_KEY` | Außerhalb von Loopback |

Setzen Sie `TRIAGE_ALLOW_EXTERNAL=1` erst, nachdem Sie geprüft haben, was den Host verlassen darf. Die lokalen Ausnahmen sind `localhost`, `127.0.0.1` und `[::1]`. Der nachverfolgte Agent akzeptiert separat `--llm mock` oder `--llm openai` mit `OPENAI_BASE_URL`, `OPENAI_MODEL` und `OPENAI_API_KEY`. Remote-Anfragen erfordern weiterhin ein Opt-in.

## Protokollformate und Kategorien

Beispielprotokolle decken pytest, unittest, Jest, Vitest, cargo test und go test ab. Nur pytest hat einen lokalen Verifizierungspfad. [Linux CI](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52179769864) führt kleine, abhängigkeitsfreie Rust- und Go-Projekte aus, die absichtlich fehlschlagen. [Diese Tests](tests/test_native_logs.py) prüfen das geparste Framework, den Testnamen, die Datei und die Zeile. Der Agent selbst führt keine Rust- oder Go-Tests aus.

- `assertion_failure`, `type_mismatch`, `null_reference`, `index_error`
- `dependency_error`, `import_error`, `timeout`, `configuration_error`
- `resource_exhaustion`, `flaky_test`, `compilation_error`, `environment_mismatch`
- `unknown`

## Benchmarks

[CPU-Vergleich dreier Modelle](experiments/cpu_advice/README.md) · Der Parser und Qwen2.5 1.5B klassifizierten jeweils 10/15 Fälle korrekt. Das 1.5B-Modell lieferte eine nützliche Ursache und Prüfung für 6/10 neue Python-Fixtures und 0/5 zuvor verwendete öffentliche Protokolle. Dies sind explorative Ergebnisse eines einzelnen Prüfers.

[Gepaarte Python-Prüfungen](docs/PYTHON_CONTROLS.md) üben 50 bestandene Läufe und 50 absichtlich fehlgeschlagene Läufe aus. Diese erzeugten Kontrollen messen die Fehlererkennung getrennt von der Kategoriegenauigkeit.

Die Genauigkeit misst, wie oft der **regelbasierte Klassifikator** mit der beschrifteten Fehlerkategorie übereinstimmte. Der separate Modellvergleich oben verwendet andere Eingaben. Der Mock verwendet skriptgesteuerte Antworten.

### Ursprüngliche echte Protokolle · 105 Fälle

Die [historische Fehleranalyse](benchmark_real/ERROR_ANALYSIS.md) verzeichnet insgesamt **83.8% regelbasierte Genauigkeit (88/105)**, mit 90.6% (48/53) auf dev und 76.9% (40/52) auf dem zurückgehaltenen eval. Die Aufteilungen teilten keine Repositories. Nur dev floss in Regeländerungen ein. Diese ausgewählten GitHub-Issue-Auszüge enthalten keine `environment_mismatch`-Fälle und keine bestandenen Protokolle, daher können sie Fehlalarme bei bestandenen Läufen nicht messen.

### Öffentlich verteilte Teilmenge · 93 echte Protokolle

Die [Lizenzprüfung vom 2026-12-28](benchmark_real/README.md) entfernte 12 Protokollauszüge und behielt Metadaten und Labels. Die [ursprünglichen Teilmengenergebnisse](benchmark_real/RESULTS.md) zeigen **86.0% regelbasierte Genauigkeit (80/93)**. Das Hinzufügen des skriptgesteuerten Mocks ergab denselben Wert. **Die Fallmischung und der Nenner haben sich geändert, daher sind die Werte nicht direkt vergleichbar.** Führen Sie `python3 benchmark_real/evaluate.py` offline aus, um nur diese 93 Protokolle zu bewerten.

### Panel öffentlicher Issues · 200 zusätzliche Fälle

Die [Feldwiedergabe](benchmark_real/field/README.md) umfasst 200 neue Repositories. Die Regeln stimmten vor und nach der Parser-Korrektur mit **171/200 (85.5%)** vorläufigen KI-Labels überein. Für dieses Panel werden nur Metadaten und Vorhersagen verteilt. Die Wiedergabe der früheren Sätze mit dem Patch ergab **81/93** und **31/35**.

[Nachverfolgung](benchmark_real/field/README.md) · 170 → 178/199 (wiederverwendet), 42 → 43/50 (neu).

### Unabhängiges Holdout2 · 35 echte Protokolle

[Holdout2](benchmark_real/holdout2/README.md) verwendet Issues aus 2019–2021 aus permissiv lizenzierten Repositories, ohne gemeinsames Repository oder Issue-URL mit dem ursprünglichen Satz. Regeln, die ohne Tuning auf diesem Satz bewertet wurden, erzielten **88.6% (31/35)**. Sie wiesen in **11.4% (4/35)** der Fälle eine falsche spezifische Kategorie zu (confident-wrong). Die Stichprobe ist klein und enthält null Fälle von `resource_exhaustion`, `configuration_error` oder `environment_mismatch`.

### Separater synthetischer Benchmark · 54 Protokolle

Die [vollständigen synthetischen Ergebnisse](benchmark/RESULTS.md) umfassen 26 Fehler und einen Erfolg pro Aufteilung. Regeln allein und Regeln mit dem skriptgesteuerten Mock klassifizierten jeweils **96.2% (25/26)** der Fehler sowohl auf dev als auch auf eval korrekt. Der Mock verifizierte einen einzelnen Beispiel-Patch, zu wenig, um eine allgemeine Korrekturrate zu schätzen.

`python scripts/run_benchmark.py --trusted-local` führt das mitgelieferte Python-Beispiel aus. Lassen Sie das Flag weg, wenn nur analysiert werden soll.

### Den echten LLM-Benchmark ausführen

Der standardmäßige Trockenlauf gibt eine Schätzung aus und sendet nichts.

```bash
python -m triage_agent.benchmark_llm --provider gemini   # or --provider ollama
TRIAGE_ALLOW_EXTERNAL=1 GEMINI_API_KEY=... python -m triage_agent.benchmark_llm --provider gemini --yes
python -m triage_agent.benchmark_llm --provider ollama --yes   # local, default llama3.2
```

Die Ausführung erfordert `--yes`. Externe Aufrufe erfordern außerdem `TRIAGE_ALLOW_EXTERNAL=1`, und entferntes Ollama erfordert zusätzlich `--allow-remote-ollama`. Der Runner verwendet standardmäßig 20 nach Sprache geschichtete eval-Fälle. Gemini-Modelle stehen auf einer Zulassungsliste, aber abgerechnete Projekte können Kosten verursachen. Siehe [Grenzen und Ausgabedateien](benchmark_real/README.md#real-llm-benchmark).

## Architektur

```mermaid
flowchart LR
    Log[Log] --> CLI[analyze / Action]
    CLI --> P{Provider}
    P --> M[Mock rules and parsers]
    P --> L[Model adapter]
    M --> R[Schreibgeschützter Bericht]
    L --> R
    Log --> A[Traced agent]
    A --> T[Log and source tools]
    A --> B[MockLLM or OpenAI-compatible]
    A --> V{Vertrauenswürdige lokale Ausführung?}
    V -->|Yes| X[Temporäre Kopien und pytest]
    V -->|No| Y[Nur Analyse]
    A --> S[Lokale Sentry-Spans]
    S -->|SENTRY_DSN| C[Sentry project]
```

## Sicherheitsmodell

- Behalten Sie `contents: read` bei und deaktivieren Sie persistierte Checkout-Zugangsdaten. Geben Sie niemals Geheimnisse oder Schreib-Tokens an Fork-PRs weiter. Optionales `pr-comment: 'true'` erfordert `pull-requests: write` und die GitHub CLI. Es zielt auf einen aktualisierbaren Kommentar bei PRs desselben Repositories und überspringt Forks.
- Behandeln Sie Protokolle, Modellausgaben und vorgeschlagene Diffs als nicht vertrauenswürdig. Führen Sie eingebettete Anweisungen niemals aus. Die Maskierung erfolgt nach bestem Bemühen. Prüfen Sie Berichte, Zusammenfassungen, Traces und Artefakte vor dem Teilen. Externe Modelle können Protokolle und Prompts erhalten, im Agentenmodus zusätzlich ausgewählten Quellcode.
- `--trusted-local` und `--demo` erlauben pytest ohne Sandbox. Temporäre Kopien, Patch-Prüfungen, eine Umgebungs-Zulassungsliste und deaktiviertes automatisches Laden von pytest-Plugins isolieren weder das Dateisystem noch das Netzwerk. Die Erkennung der Sandbox-Binärdatei ist informativ. Siehe [Security](SECURITY.md).

## Einschränkungen

Benutzerdefinierte Reporter, abgeschnittene Protokolle und mehrere Fehler können die Verifizierung verhindern. Die Mock-Korrektur zielt auf den skalaren Indexierungsfehler des Beispiels. Patch-Schutzmechanismen lehnen Teständerungen ab und können auch gültige Quelländerungen ablehnen. Bestandene Tests können keine semantische Korrektheit beweisen. Das Wheel erfordert explizite Projekt- und Protokollpfade für Agentenläufe. Verwenden Sie den Checkout für die Demo.

## Ein Werkzeug wählen

| Werkzeugkategorie | Typischer Fokus | Umfang dieses Projekts |
|---|---|---|
| CI-Protokollzusammenfasser | Breite Build-Ausgabe verdichten | Test-IDs, Orte und Belege aus einem Protokoll extrahieren |
| Detektoren für instabile Tests | Wiederholte Ergebnisse über Läufe vergleichen | Hinweise in einem Protokoll markieren, ohne die Flake-Häufigkeit zu schätzen |
| SWE-Agenten | Ein Repository über Aufgaben hinweg erkunden und ändern | Begrenzte Zeilenersetzungen in wegwerfbaren pytest-Kopien prüfen |

## Sentry AI Agent Tracing

Vergleichen Sie aus einem bearbeitbaren Checkout den absichtlichen Pfadfehler mit dem korrigierten Agenten. Diese Demo **führt das mitgelieferte Beispiel aus** und erwartet, dass der fehlerhafte Lauf unverifiziert bleibt und der korrigierte Lauf verifiziert wird.

```bash
unset SENTRY_DSN
triage-agent --demo --out ./local-results
```

Der fehlerhafte Agent wiederholt denselben fehlenden CI-Pfad dreimal. Der korrigierte Agent ordnet das längste vorhandene Suffix innerhalb des Repositories zu. Vergleichen Sie `spans_buggy.jsonl` und `spans_fixed.jsonl` anhand der Konversations-ID (`triage-buggy`, `triage-fixed`).

```text
triage.run
└── gen_ai.invoke_agent
    ├── gen_ai.chat
    ├── gen_ai.execute_tool
    └── triage.verify
```

Das SDK erfasst Spans lokal. Das Setzen von `SENTRY_DSN` leitet Umschläge unabhängig vom Modell-Opt-in auch an Sentry weiter. Setzen Sie `SENTRY_ENVIRONMENT`, um Läufe zu unterscheiden. Prüfen Sie `error.type`, `triage.retry_of_failed_call`, `triage.verified` und `triage.token_source`. Mock-Tokenzahlen schätzen die Zeichenzahl geteilt durch vier.

Der [historische Viewer](https://homesweetlove.github.io/test-failure-triage-agent/) verwendet synthetische v0.1-Aufnahmen mit vollständigen Nachrichten und Medianen aus sieben Läufen. Diese stammen aus der Zeit vor dem aktuellen Verifizierer. Zwei historische Sentry-Cloud-Traces verwendeten SDK 3.1.0, die Umgebung `demo-clean` und ein Mock-Modell.

| Lauf | Trace-ID | Chat-Aufrufe | Tool-Aufrufe | Tool-Fehler |
|---|---|---:|---:|---:|
| buggy | `179e5677c7fe43f6a188af9c1c8d3767` | 7 | 6 | 4 |
| fixed | `a84fba3b1a724e0bb5a70b57e84cf33a` | 5 | 4 | 0 |

## Mitwirken

[Beitragsleitfaden](CONTRIBUTING.md) · [Erste Issues](docs/GOOD_FIRST_ISSUES.md) · [Änderungsprotokoll](CHANGELOG.md) · [Marketplace-Checkliste](docs/MARKETPLACE.md) · [PyPI-Checkliste](docs/PYPI.md)

## Lizenz

[Apache-2.0](LICENSE)
