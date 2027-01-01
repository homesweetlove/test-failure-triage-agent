<p align="center">
  <a href="./README.md">English</a> |
  <a href="./README.ko.md">한국어</a> |
  <a href="./README.ja.md">日本語</a> |
  <a href="./README.zh-CN.md">简体中文</a> |
  <a href="./README.es.md">Español</a> |
  <a href="./README.de.md">Deutsch</a> |
  <strong>Français</strong>
</p>

# Test Failure Triage Agent

Transforme un journal de test en échec en un rapport indiquant le test en échec, l’emplacement dans le code, la cause probable et la vérification suivante.

[Essayer la démo en direct](https://homesweetlove.github.io/test-failure-triage-agent/play/) · [Exemple de rapport HTML](docs/report-demo.html) · [Visionneuse de traces](https://homesweetlove.github.io/test-failure-triage-agent/)

**Version 1.0.0.** Utilisez l’analyse en lecture seule avec une relecture humaine. L’usage en production reste non vérifié. La publication sur Marketplace et PyPI est en attente. Les [tests hors ligne](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52178708519) et l’[auto-test de l’Action simulée](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52178708370) ont réussi sur des runners hébergés par GitHub. Un [pilote de modèle local](docs/ADVICE.md) a exercé les conseils optionnels. La [création et la mise à jour des commentaires de PR](docs/PR_COMMENT_VERIFICATION.md) ont réussi sur GitHub. Les appels de modèles externes restent non vérifiés.

## Démarrage rapide en 30 secondes

Depuis ce checkout, avec Python 3.10+, exécutez le mock déterministe gratuitement. Aucune installation, clé d’API, appel réseau ni exécution de tests n’est nécessaire.

```bash
python3 -m triage_agent analyze --log examples/pytest_failure.log --provider mock
```

**Sortie CLI réelle (abrégée)** d’un journal pytest synthétique avec le mock fondé sur des règles. Aucun LLM réel n’a été exécuté et aucun correctif n’a été vérifié.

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

## Conserver le diagnostic et ajouter les conseils du modèle

Le mode `direct` par défaut conserve le comportement d’origine. Choisissez `hybrid` pour un conseil à chaque échec, ou `selective` pour les diagnostics à faible confiance ou inconnus. Dans les deux modes, l’analyseur décide de la catégorie et de l’emplacement, même si le modèle échoue. Cet exemple nécessite un serveur Ollama en cours d’exécution avec le modèle installé.

```bash
python3 -m triage_agent analyze --log examples/pytest_failure.log --mode hybrid --provider ollama --model llama3.2
```

L’Action accepte aussi `mode`. Traitez le champ JSON `advice` comme non vérifié. [Utilisation et pilote CPU](docs/ADVICE.md)

## GitHub Actions

Ajoutez ces étapes après le checkout et l’installation des dépendances dans un job avec `permissions: {contents: read}`. Bash explicite active la détection d’échec du pipeline, de sorte que `tee` conserve le journal et que pytest puisse encore faire échouer le job.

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

**Épinglez un SHA de commit complet relu** contenant [action.yml](action.yml) avant utilisation. `@main` est un substitut mobile. Voir le [workflow complet](examples/github-actions/usage.yml).

L’Action analyse uniquement les journaux. Fournissez un fichier régulier d’au plus 2 MiB. Les journaux plus volumineux ignorent l’analyse et renvoient un chemin de rapport vide. Elle écrit un résumé de job ainsi que des fichiers Markdown et JSON temporaires. `report-format` sélectionne `markdown`, `json` ou `both` (par défaut, Markdown en principal). Enregistrez `steps.triage.outputs.report-path` avant la fin du job si nécessaire. `verified` vaut toujours `false`. Les journaux de tests réussis produisent `category=none`. Le point d’entrée traite les erreurs d’analyse en renvoyant zéro avec `category=unknown` et un chemin éventuellement vide.

La valeur par défaut de `timeout-minutes` est 5. Sans minuteurs d’intervalle, seules les requêtes au fournisseur sont bornées. Pour `max-cost-usd` externe, définissez `TRIAGE_PRICES_USD_PER_MILLION` avec les tarifs USD d’entrée et de sortie par million de tokens, séparés par des virgules. Les estimations et les contrôles après une réponse ne peuvent pas garantir un plafond de dépenses.

## CLI

Installez depuis les sources dans un environnement virtuel pour la commande console et l’agent tracé. `python -m triage_agent` accepte les mêmes arguments.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
triage-agent analyze --log examples/pytest_failure.log --format json
triage-agent analyze --log examples/pytest_failure.log --format html --out report.html
```

`analyze` affiche Markdown par défaut. Un journal de réussite reconnu produit le JSON `null`. Le code de sortie 0 signifie que le rapport a été généré, y compris pour un test en échec. Les erreurs d’entrée ou de fournisseur déjà traitées renvoient 1.

Pour l’agent tracé, installez les dépendances du projet cible et passez un journal pytest complet ainsi qu’un répertoire de sortie accessible en écriture. La première commande laisse l’exécution désactivée. La seconde **exécute du code de confiance et les modifications proposées sans sandbox**. Utilisez un hôte jetable et isolé, sans identifiants.

```bash
unset SENTRY_DSN
triage-agent --repo ./my-project --log ./pytest.log --out ./local-results
triage-agent --repo ./my-project --log ./pytest.log --out ./local-results --trusted-local --max-fix-attempts 3
```

Sous Linux, ajoutez `--bwrap` à `triage-agent --demo` ou remplacez `--trusted-local` par cette option. Chaque exécution pytest nécessite bubblewrap, des espaces de noms réseau et processus séparés, et une copie temporaire du projet. Un échec de configuration arrête la vérification. Utilisez du code de confiance sur un hôte jetable. Voir les [limites](SECURITY.md).


Inspectez `result_fixed.json` et `spans_fixed.jsonl`. Une seule exécution de l’agent renvoie 0 pour un correctif vérifié et 1 sinon, y compris pour l’analyse seule. La vérification exige un seul ID pytest en échec dans le résumé, une baseline fraîche qui le reproduit, des réussites explicites de ce test lors de l’exécution ciblée et de la suite complète, et une exécution complète réussie qui conserve les réussites antérieures. Les modifications restent dans des copies temporaires.

## Fournisseurs

Utilisez `--provider` et le `--model` optionnel avec `analyze`, ou les entrées `provider` et `model` de l’Action. Seul le mock a été exercé de bout en bout. Les autres adaptateurs ont été testés avec des réponses simulées.

| Fournisseur | Environnement | Consentement externe |
|---|---|---|
| `mock` | Aucun | Règles hors ligne |
| `openai` | `OPENAI_API_KEY` | Requis |
| `anthropic` | `ANTHROPIC_API_KEY` | Requis |
| `gemini` | `GEMINI_API_KEY` ou `GOOGLE_API_KEY` | Requis |
| `ollama` | `OLLAMA_BASE_URL` (par défaut `http://localhost:11434`) | Hors loopback |
| `openai-compatible` | `LLM_BASE_URL` (par défaut `http://localhost:8080/v1`), `LLM_API_KEY` optionnel | Hors loopback |

Définissez `TRIAGE_ALLOW_EXTERNAL=1` seulement après avoir examiné ce qui peut quitter l’hôte. Les exceptions locales sont `localhost`, `127.0.0.1` et `[::1]`. L’agent tracé accepte séparément `--llm mock` ou `--llm openai` avec `OPENAI_BASE_URL`, `OPENAI_MODEL` et `OPENAI_API_KEY`. Les requêtes distantes exigent toujours un consentement.

## Formats de journaux et catégories

Les journaux d’exemple couvrent pytest, unittest, Jest, Vitest, cargo test et go test. Seul pytest dispose d’un chemin de vérification local. [Linux CI](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52179769864) exécute de petits projets Rust et Go sans dépendances, qui échouent volontairement. [Ces tests](tests/test_native_logs.py) vérifient le framework, le nom du test, le fichier et la ligne analysés. L’agent lui-même n’exécute pas les tests Rust ou Go.

- `assertion_failure`, `type_mismatch`, `null_reference`, `index_error`
- `dependency_error`, `import_error`, `timeout`, `configuration_error`
- `resource_exhaustion`, `flaky_test`, `compilation_error`, `environment_mismatch`
- `unknown`

## Benchmarks

[Comparaison CPU de trois modèles](experiments/cpu_advice/README.md) · L’analyseur et Qwen2.5 1.5B ont chacun classé correctement 10/15 cas. Le modèle 1.5B a produit une cause et une vérification utiles pour 6/10 nouveaux fixtures Python et 0/5 journaux publics déjà utilisés. Ce sont des résultats exploratoires d’un seul relecteur.

Les [contrôles Python appariés](docs/PYTHON_CONTROLS.md) exercent 50 exécutions réussies et 50 exécutions volontairement en échec. Ces contrôles générés mesurent la détection d’échec séparément de l’exactitude de catégorie.

L’exactitude mesure la fréquence à laquelle le **classifieur fondé sur des règles** a correspondu à la catégorie d’échec étiquetée. La comparaison de modèles ci-dessus utilise des entrées différentes. Le mock utilise des réponses scriptées.

### Journaux réels d’origine · 105 cas

L’[analyse historique des erreurs](benchmark_real/ERROR_ANALYSIS.md) enregistre une **exactitude fondée sur des règles de 83.8% (88/105)** au total, avec 90.6% (48/53) sur dev et 76.9% (40/52) sur l’eval retenu. Les partitions ne partageaient aucun dépôt. Seul dev a informé les changements de règles. Ces extraits sélectionnés d’issues GitHub ne contiennent ni cas `environment_mismatch` ni journaux de réussite, donc ils ne peuvent pas mesurer les fausses alarmes sur les exécutions réussies.

### Sous-ensemble distribué publiquement · 93 journaux réels

L’[audit de licence du 2026-12-28](benchmark_real/README.md) a retiré 12 extraits de journaux tout en conservant les métadonnées et les étiquettes. Les [résultats d’origine du sous-ensemble](benchmark_real/RESULTS.md) montrent une **exactitude fondée sur des règles de 86.0% (80/93)**. L’ajout du mock scripté a donné le même score. **Le mélange de cas et le dénominateur ont changé, donc les scores ne sont pas directement comparables.** Exécutez `python3 benchmark_real/evaluate.py` hors ligne pour évaluer uniquement ces 93 journaux.

### Panel d’issues publics · 200 cas supplémentaires

La [relecture de terrain](benchmark_real/field/README.md) couvre 200 nouveaux dépôts. Les règles ont correspondu à **171/200 (85.5%)** des étiquettes IA provisoires, avant et après le correctif de l’analyseur. Seuls les métadonnées et les prédictions sont distribués pour ce panel. La relecture des ensembles antérieurs avec le correctif a donné **81/93** et **31/35**.

[Suivi](benchmark_real/field/README.md) · 170 → 178/199 (réutilisés), 42 → 43/50 (nouveaux).

### Holdout2 indépendant · 35 journaux réels

[Holdout2](benchmark_real/holdout2/README.md) utilise des issues de 2019–2021 provenant de dépôts sous licence permissive, sans dépôt ni URL d’issue partagés avec l’ensemble d’origine. Les règles évaluées sans réglage sur cet ensemble ont obtenu **88.6% (31/35)**. Elles ont attribué une catégorie spécifique incorrecte dans **11.4% (4/35)** des cas (confident-wrong). L’échantillon est petit et contient zéro cas de `resource_exhaustion`, `configuration_error` ou `environment_mismatch`.

### Benchmark synthétique distinct · 54 journaux

Les [résultats synthétiques complets](benchmark/RESULTS.md) couvrent 26 échecs et une réussite par partition. Les règles seules et les règles avec le mock scripté ont chacune classé correctement **96.2% (25/26)** des échecs, sur dev comme sur eval. Le mock a vérifié un seul correctif d’exemple, trop peu pour estimer un taux général de correction.

`python scripts/run_benchmark.py --trusted-local` exécute l’exemple Python fourni. Omettez le drapeau pour l’analyse seule.

### Exécuter le benchmark LLM réel

L’exécution à blanc par défaut affiche une estimation et n’envoie rien.

```bash
python -m triage_agent.benchmark_llm --provider gemini   # or --provider ollama
TRIAGE_ALLOW_EXTERNAL=1 GEMINI_API_KEY=... python -m triage_agent.benchmark_llm --provider gemini --yes
python -m triage_agent.benchmark_llm --provider ollama --yes   # local, default llama3.2
```

L’exécution nécessite `--yes`. Les appels externes nécessitent aussi `TRIAGE_ALLOW_EXTERNAL=1`, et Ollama distant nécessite en plus `--allow-remote-ollama`. Le runner utilise par défaut 20 cas d’eval stratifiés par langue. Les modèles Gemini sont sur liste d’autorisation, mais les projets facturés peuvent entraîner des frais. Voir [limites et fichiers de sortie](benchmark_real/README.md#real-llm-benchmark).

## Architecture

```mermaid
flowchart LR
    Log[Log] --> CLI[analyze / Action]
    CLI --> P{Provider}
    P --> M[Mock rules and parsers]
    P --> L[Model adapter]
    M --> R[Rapport en lecture seule]
    L --> R
    Log --> A[Traced agent]
    A --> T[Log and source tools]
    A --> B[MockLLM or OpenAI-compatible]
    A --> V{Exécution locale de confiance ?}
    V -->|Yes| X[Copies temporaires et pytest]
    V -->|No| Y[Analyse seule]
    A --> S[Spans Sentry locaux]
    S -->|SENTRY_DSN| C[Sentry project]
```

## Modèle de sécurité

- Conservez `contents: read` et désactivez les identifiants de checkout persistés. N’exposez jamais de secrets ni de jetons d’écriture aux PR de forks. L’option `pr-comment: 'true'` nécessite `pull-requests: write` et GitHub CLI. Elle vise un commentaire actualisable sur les PR du même dépôt et ignore les forks.
- Traitez les journaux, la sortie du modèle et les diffs suggérés comme non fiables. N’exécutez jamais les instructions intégrées. Le masquage est au mieux. Relisez les rapports, résumés, traces et artefacts avant de les partager. Les modèles externes peuvent recevoir les journaux et les invites, ainsi qu’une source sélectionnée en mode agent.
- `--trusted-local` et `--demo` autorisent pytest sans sandbox. Les copies temporaires, les contrôles de correctifs, une liste d’autorisation d’environnement et le chargement automatique désactivé des plugins pytest n’isolent ni le système de fichiers ni le réseau. La détection du binaire de sandbox est informative. Voir [Security](SECURITY.md).

## Limitations

Les reporters personnalisés, les journaux tronqués et les échecs multiples peuvent empêcher la vérification. Le correctif du mock cible l’erreur d’indexation scalaire de l’exemple. Les gardes de correctifs rejettent les modifications de tests et peuvent aussi rejeter des modifications valides du code source. Des tests réussis ne peuvent pas prouver la correction sémantique. Le wheel exige des chemins explicites de projet et de journal pour les exécutions de l’agent. Utilisez le checkout pour la démo.

## Choisir un outil

| Catégorie d’outil | Focus habituel | Périmètre de ce projet |
|---|---|---|
| Résumeurs de journaux CI | Condenser une large sortie de build | Extraire les ID de tests, emplacements et preuves d’un journal |
| Détecteurs de tests instables | Comparer des résultats répétés entre exécutions | Signaler des indices dans un journal sans estimer la fréquence d’instabilité |
| Agents SWE | Explorer et modifier un dépôt au fil des tâches | Vérifier des remplacements de lignes bornés dans des copies pytest jetables |

## Sentry AI Agent Tracing

Depuis un checkout éditable, comparez le bug de chemin intentionnel avec l’agent corrigé. Cette démo **exécute l’exemple fourni** et s’attend à ce que l’exécution boguée reste non vérifiée et que l’exécution corrigée soit vérifiée.

```bash
unset SENTRY_DSN
triage-agent --demo --out ./local-results
```

L’agent bogué réessaie trois fois le même chemin CI manquant. L’agent corrigé associe le plus long suffixe existant à l’intérieur du dépôt. Comparez `spans_buggy.jsonl` et `spans_fixed.jsonl` par ID de conversation (`triage-buggy`, `triage-fixed`).

```text
triage.run
└── gen_ai.invoke_agent
    ├── gen_ai.chat
    ├── gen_ai.execute_tool
    └── triage.verify
```

Le SDK capture les spans localement. Définir `SENTRY_DSN` transfère aussi les enveloppes vers Sentry, indépendamment du consentement du modèle. Définissez `SENTRY_ENVIRONMENT` pour distinguer les exécutions. Inspectez `error.type`, `triage.retry_of_failed_call`, `triage.verified` et `triage.token_source`. Les décomptes de tokens du mock estiment le nombre de caractères divisé par quatre.

La [visionneuse historique](https://homesweetlove.github.io/test-failure-triage-agent/) utilise des captures synthétiques v0.1 avec des messages complets et des médianes de sept exécutions. Elles précèdent le vérificateur actuel. Deux traces historiques Sentry Cloud ont utilisé le SDK 3.1.0, l’environnement `demo-clean` et un modèle mock.

| Exécution | ID de trace | Appels de chat | Appels d’outil | Erreurs d’outil |
|---|---|---:|---:|---:|
| buggy | `179e5677c7fe43f6a188af9c1c8d3767` | 7 | 6 | 4 |
| fixed | `a84fba3b1a724e0bb5a70b57e84cf33a` | 5 | 4 | 0 |

## Contribuer

[Guide de contribution](CONTRIBUTING.md) · [Premiers issues](docs/GOOD_FIRST_ISSUES.md) · [Journal des modifications](CHANGELOG.md) · [Liste de contrôle Marketplace](docs/MARKETPLACE.md) · [Liste de contrôle PyPI](docs/PYPI.md)

## Licence

[Apache-2.0](LICENSE)
