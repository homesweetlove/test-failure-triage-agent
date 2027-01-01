<p align="center">
  <a href="./README.md">English</a> |
  <a href="./README.ko.md">한국어</a> |
  <a href="./README.ja.md">日本語</a> |
  <a href="./README.zh-CN.md">简体中文</a> |
  <strong>Español</strong> |
  <a href="./README.de.md">Deutsch</a> |
  <a href="./README.fr.md">Français</a>
</p>

# Test Failure Triage Agent

Convierte un registro de prueba fallida en un informe con la prueba fallida, la ubicación en el código, la causa probable y la siguiente comprobación.

[Probar la demo en vivo](https://homesweetlove.github.io/test-failure-triage-agent/play/) · [Informe HTML de ejemplo](docs/report-demo.html) · [Visor de trazas](https://homesweetlove.github.io/test-failure-triage-agent/)

**Versión 1.0.0.** Use el análisis de solo lectura con revisión humana. El uso en producción sigue sin verificarse. La publicación en Marketplace y PyPI está pendiente. Las [pruebas sin conexión](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52178708519) y la [autoprueba de la Action simulada](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52178708370) pasaron en ejecutores alojados por GitHub. Un [piloto con modelo local](docs/ADVICE.md) ejercitó el consejo opcional. La [creación y actualización de comentarios en PR](docs/PR_COMMENT_VERIFICATION.md) pasó en GitHub. Las llamadas a modelos externos siguen sin verificarse.

## Inicio rápido en 30 segundos

Desde este checkout, con Python 3.10+, ejecute el mock determinista de forma gratuita. No se necesita instalación, clave de API, llamada de red ni ejecución de pruebas.

```bash
python3 -m triage_agent analyze --log examples/pytest_failure.log --provider mock
```

**Salida real de la CLI (abreviada)** de un registro pytest sintético usando el mock basado en reglas. No se ejecutó un LLM real y no se verificó ningún parche.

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

## Conservar el diagnóstico y añadir consejo del modelo

El modo predeterminado `direct` conserva el comportamiento original. Elija `hybrid` para obtener consejo en cada fallo o `selective` para diagnósticos de baja confianza o desconocidos. En ambos modos el analizador decide la categoría y la ubicación, incluso si el modelo falla. Este ejemplo requiere un servidor Ollama en ejecución con el modelo instalado.

```bash
python3 -m triage_agent analyze --log examples/pytest_failure.log --mode hybrid --provider ollama --model llama3.2
```

La Action también acepta `mode`. Trate el campo JSON `advice` como no verificado. [Uso y piloto de CPU](docs/ADVICE.md)

## GitHub Actions

Añada estos pasos después del checkout y de la instalación de dependencias en un trabajo con `permissions: {contents: read}`. Bash explícito permite detectar fallos de la tubería, de modo que `tee` conserva el registro y pytest aún puede hacer fallar el trabajo.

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

**Fije un SHA de commit completo revisado** que contenga [action.yml](action.yml) antes de usarlo. `@main` es un marcador móvil. Consulte el [flujo de trabajo completo](examples/github-actions/usage.yml).

La Action solo analiza registros. Proporcione un archivo regular de hasta 2 MiB. Los registros más grandes omiten el análisis y devuelven una ruta de informe vacía. Escribe un resumen del trabajo y archivos Markdown y JSON temporales. `report-format` selecciona `markdown`, `json` o `both` (predeterminado, Markdown como principal). Guarde `steps.triage.outputs.report-path` antes de que termine el trabajo si lo necesita. `verified` es siempre `false`. Los registros de pruebas superadas producen `category=none`. El punto de entrada trata los errores de análisis devolviendo cero con `category=unknown` y una ruta que puede estar vacía.

El `timeout-minutes` predeterminado es 5. Sin temporizadores de intervalo, solo se acotan las solicitudes al proveedor. Para `max-cost-usd` externo, asigne a `TRIAGE_PRICES_USD_PER_MILLION` las tarifas en USD de entrada y salida por millón de tokens, separadas por comas. Las estimaciones y las comprobaciones posteriores a una respuesta no pueden garantizar un tope de gasto.

## CLI

Instale desde el código fuente en un entorno virtual para el comando de consola y el agente con trazas. `python -m triage_agent` acepta los mismos argumentos.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
triage-agent analyze --log examples/pytest_failure.log --format json
triage-agent analyze --log examples/pytest_failure.log --format html --out report.html
```

`analyze` imprime Markdown de forma predeterminada. Un registro de éxito reconocido produce JSON `null`. El código de salida 0 significa que se generó el informe, incluso si una prueba falló. Los errores de entrada o de proveedor ya tratados devuelven 1.

Para el agente con trazas, instale las dependencias del proyecto de destino y pase un registro pytest completo y un directorio de salida con permiso de escritura. El primer comando deja la ejecución desactivada. El segundo **ejecuta código de confianza y los cambios propuestos sin un sandbox**. Use un host desechable y aislado sin credenciales.

```bash
unset SENTRY_DSN
triage-agent --repo ./my-project --log ./pytest.log --out ./local-results
triage-agent --repo ./my-project --log ./pytest.log --out ./local-results --trusted-local --max-fix-attempts 3
```

En Linux, añada `--bwrap` a `triage-agent --demo` o úselo en lugar de `--trusted-local`. Cada ejecución de pytest requiere bubblewrap, espacios de nombres de red y de proceso separados y una copia temporal del proyecto. Un fallo de configuración detiene la verificación. Use código de confianza en un host desechable. Consulte los [límites](SECURITY.md).


Inspeccione `result_fixed.json` y `spans_fixed.jsonl`. Una sola ejecución del agente devuelve 0 si la corrección está verificada y 1 en caso contrario, incluido el análisis solo. La verificación requiere un único ID de pytest fallido en el resumen, una línea base nueva que lo reproduzca, pases explícitos de ese test en la ejecución enfocada y en la suite completa, y una ejecución completa correcta que conserve los pases anteriores. Los cambios permanecen en copias temporales.

## Proveedores

Use `--provider` y el `--model` opcional con `analyze`, o las entradas `provider` y `model` de la Action. Solo el mock se ejercitó de extremo a extremo. Los demás adaptadores se probaron con respuestas simuladas.

| Proveedor | Entorno | Consentimiento externo |
|---|---|---|
| `mock` | Ninguno | Reglas sin conexión |
| `openai` | `OPENAI_API_KEY` | Obligatorio |
| `anthropic` | `ANTHROPIC_API_KEY` | Obligatorio |
| `gemini` | `GEMINI_API_KEY` o `GOOGLE_API_KEY` | Obligatorio |
| `ollama` | `OLLAMA_BASE_URL` (predeterminado `http://localhost:11434`) | Fuera de loopback |
| `openai-compatible` | `LLM_BASE_URL` (predeterminado `http://localhost:8080/v1`), `LLM_API_KEY` opcional | Fuera de loopback |

Establezca `TRIAGE_ALLOW_EXTERNAL=1` solo después de revisar qué puede salir del host. Las excepciones locales son `localhost`, `127.0.0.1` y `[::1]`. El agente con trazas acepta por separado `--llm mock` o `--llm openai` con `OPENAI_BASE_URL`, `OPENAI_MODEL` y `OPENAI_API_KEY`. Las solicitudes remotas siguen requiriendo consentimiento.

## Formatos de registro y categorías

Los registros de ejemplo cubren pytest, unittest, Jest, Vitest, cargo test y go test. Solo pytest tiene una ruta de verificación local. [Linux CI](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52179769864) ejecuta proyectos pequeños de Rust y Go, sin dependencias, que fallan a propósito. [Estas pruebas](tests/test_native_logs.py) comprueban el framework, el nombre de la prueba, el archivo y la línea analizados. El agente en sí no ejecuta pruebas de Rust ni de Go.

- `assertion_failure`, `type_mismatch`, `null_reference`, `index_error`
- `dependency_error`, `import_error`, `timeout`, `configuration_error`
- `resource_exhaustion`, `flaky_test`, `compilation_error`, `environment_mismatch`
- `unknown`

## Benchmarks

[Comparación de tres modelos en CPU](experiments/cpu_advice/README.md) · El analizador y Qwen2.5 1.5B clasificaron correctamente 10/15 casos cada uno. El modelo 1.5B produjo una causa y una comprobación útiles en 6/10 fixtures nuevos de Python y en 0/5 registros públicos usados anteriormente. Estos son resultados exploratorios de un solo revisor.

Las [comprobaciones emparejadas de Python](docs/PYTHON_CONTROLS.md) ejercitan 50 ejecuciones que pasan y 50 ejecuciones que fallan a propósito. Estos controles generados miden la detección de fallos por separado de la precisión de categoría.

La precisión mide con qué frecuencia el **clasificador basado en reglas** coincidió con la categoría de fallo etiquetada. La comparación de modelos anterior usa entradas distintas. El mock usa respuestas programadas.

### Registros reales originales · 105 casos

El [análisis histórico de errores](benchmark_real/ERROR_ANALYSIS.md) registra una **precisión basada en reglas del 83.8% (88/105)** en total, con 90.6% (48/53) en dev y 76.9% (40/52) en el eval retenido. Las particiones no compartieron repositorios. Solo dev informó los cambios de reglas. Estos extractos seleccionados de issues de GitHub no contienen casos de `environment_mismatch` ni registros de éxito, por lo que no pueden medir falsas alarmas en ejecuciones que pasan.

### Subconjunto distribuido públicamente · 93 registros reales

La [auditoría de licencias del 2026-12-28](benchmark_real/README.md) eliminó 12 extractos de registro y conservó metadatos y etiquetas. Los [resultados originales del subconjunto](benchmark_real/RESULTS.md) muestran una **precisión basada en reglas del 86.0% (80/93)**. Añadir el mock programado dio la misma puntuación. **La mezcla de casos y el denominador cambiaron, por lo que las puntuaciones no son directamente comparables.** Ejecute `python3 benchmark_real/evaluate.py` sin conexión para evaluar solo estos 93 registros.

### Panel de issues públicos · 200 casos adicionales

La [reproducción de campo](benchmark_real/field/README.md) cubre 200 repositorios nuevos. Las reglas coincidieron con **171/200 (85.5%)** de las etiquetas provisionales de IA tanto antes como después de la corrección del analizador. De este panel solo se distribuyen metadatos y predicciones. Reproducir los conjuntos anteriores con el parche dio **81/93** y **31/35**.

[Seguimiento](benchmark_real/field/README.md) · 170 → 178/199 (reutilizados), 42 → 43/50 (nuevos).

### Holdout2 independiente · 35 registros reales

[Holdout2](benchmark_real/holdout2/README.md) usa issues de 2019–2021 de repositorios con licencias permisivas, sin compartir repositorio ni URL de issue con el conjunto original. Las reglas evaluadas sin ajuste en este conjunto obtuvieron **88.6% (31/35)**. Asignaron una categoría específica incorrecta en el **11.4% (4/35)** de los casos (confident-wrong). La muestra es pequeña y contiene cero casos de `resource_exhaustion`, `configuration_error` o `environment_mismatch`.

### Benchmark sintético separado · 54 registros

Los [resultados sintéticos completos](benchmark/RESULTS.md) cubren 26 fallos y un éxito por partición. Las reglas solas y las reglas con el mock programado clasificaron correctamente el **96.2% (25/26)** de los fallos tanto en dev como en eval. El mock verificó un único parche de ejemplo, demasiado poco para estimar una tasa general de corrección.

`python scripts/run_benchmark.py --trusted-local` ejecuta el ejemplo de Python incluido. Omita la marca para solo analizar.

### Ejecutar el benchmark real de LLM

La ejecución en seco predeterminada imprime una estimación y no envía nada.

```bash
python -m triage_agent.benchmark_llm --provider gemini   # or --provider ollama
TRIAGE_ALLOW_EXTERNAL=1 GEMINI_API_KEY=... python -m triage_agent.benchmark_llm --provider gemini --yes
python -m triage_agent.benchmark_llm --provider ollama --yes   # local, default llama3.2
```

La ejecución requiere `--yes`. Las llamadas externas también requieren `TRIAGE_ALLOW_EXTERNAL=1`, y Ollama remoto requiere además `--allow-remote-ollama`. El ejecutor usa de forma predeterminada 20 casos de eval estratificados por idioma. Los modelos Gemini están en una lista de permitidos, pero los proyectos con facturación pueden generar cargos. Consulte [límites y archivos de salida](benchmark_real/README.md#real-llm-benchmark).

## Arquitectura

```mermaid
flowchart LR
    Log[Log] --> CLI[analyze / Action]
    CLI --> P{Provider}
    P --> M[Mock rules and parsers]
    P --> L[Model adapter]
    M --> R[Informe de solo lectura]
    L --> R
    Log --> A[Traced agent]
    A --> T[Log and source tools]
    A --> B[MockLLM or OpenAI-compatible]
    A --> V{¿Ejecución local de confianza?}
    V -->|Yes| X[Copias temporales y pytest]
    V -->|No| Y[Solo análisis]
    A --> S[Spans locales de Sentry]
    S -->|SENTRY_DSN| C[Sentry project]
```

## Modelo de seguridad

- Mantenga `contents: read` y desactive las credenciales de checkout persistidas. Nunca exponga secretos ni tokens de escritura a PR de forks. El `pr-comment: 'true'` opcional requiere `pull-requests: write` y GitHub CLI. Se dirige a un comentario actualizable en PR del mismo repositorio y omite los forks.
- Trate los registros, la salida del modelo y los diffs sugeridos como no confiables. Nunca ejecute instrucciones incrustadas. El enmascaramiento es de mejor esfuerzo. Revise informes, resúmenes, trazas y artefactos antes de compartirlos. Los modelos externos pueden recibir registros e indicaciones, además de código fuente seleccionado en modo agente.
- `--trusted-local` y `--demo` permiten pytest sin sandbox. Las copias temporales, las comprobaciones de parches, una lista de permitidos de entorno y la desactivación de la carga automática de plugins de pytest no aíslan el sistema de archivos ni la red. La detección del binario de sandbox es informativa. Consulte [Security](SECURITY.md).

## Limitaciones

Los reporteros personalizados, los registros truncados y varios fallos pueden impedir la verificación. La corrección del mock apunta al error de indexación escalar del ejemplo. Las protecciones de parches rechazan ediciones de pruebas y también pueden rechazar ediciones válidas del código fuente. Que las pruebas pasen no puede demostrar corrección semántica. El wheel requiere rutas explícitas de proyecto y de registro para las ejecuciones del agente. Use el checkout para la demo.

## Elegir una herramienta

| Categoría de herramienta | Enfoque habitual | Alcance de este proyecto |
|---|---|---|
| Resumidores de registros de CI | Condensar una salida de compilación amplia | Extraer IDs de prueba, ubicaciones y evidencia de un registro |
| Detectores de pruebas inestables | Comparar resultados repetidos entre ejecuciones | Señalar indicios en un registro sin estimar la frecuencia de inestabilidad |
| Agentes SWE | Explorar y cambiar un repositorio a lo largo de tareas | Comprobar reemplazos de línea acotados en copias desechables de pytest |

## Sentry AI Agent Tracing

Desde un checkout editable, compare el error de ruta intencional con el agente corregido. Esta demo **ejecuta el ejemplo incluido** y espera que la ejecución con el error permanezca sin verificar y que la ejecución corregida se verifique.

```bash
unset SENTRY_DSN
triage-agent --demo --out ./local-results
```

El agente con el error reintenta tres veces la misma ruta de CI ausente. El agente corregido asigna el sufijo existente más largo dentro del repositorio. Compare `spans_buggy.jsonl` y `spans_fixed.jsonl` por ID de conversación (`triage-buggy`, `triage-fixed`).

```text
triage.run
└── gen_ai.invoke_agent
    ├── gen_ai.chat
    ├── gen_ai.execute_tool
    └── triage.verify
```

El SDK captura los spans localmente. Establecer `SENTRY_DSN` también reenvía sobres a Sentry con independencia del consentimiento del modelo. Establezca `SENTRY_ENVIRONMENT` para distinguir ejecuciones. Inspeccione `error.type`, `triage.retry_of_failed_call`, `triage.verified` y `triage.token_source`. Los recuentos de tokens del mock estiman los caracteres divididos entre cuatro.

El [visor histórico](https://homesweetlove.github.io/test-failure-triage-agent/) usa capturas sintéticas v0.1 con mensajes completos y medianas de siete ejecuciones. Estas son anteriores al verificador actual. Dos trazas históricas de Sentry Cloud usaron el SDK 3.1.0, el entorno `demo-clean` y un modelo mock.

| Ejecución | ID de traza | Llamadas de chat | Llamadas de herramienta | Errores de herramienta |
|---|---|---:|---:|---:|
| buggy | `179e5677c7fe43f6a188af9c1c8d3767` | 7 | 6 | 4 |
| fixed | `a84fba3b1a724e0bb5a70b57e84cf33a` | 5 | 4 | 0 |

## Contribuir

[Guía de contribución](CONTRIBUTING.md) · [Primeros issues](docs/GOOD_FIRST_ISSUES.md) · [Registro de cambios](CHANGELOG.md) · [Lista de comprobación de Marketplace](docs/MARKETPLACE.md) · [Lista de comprobación de PyPI](docs/PYPI.md)

## Licencia

[Apache-2.0](LICENSE)
