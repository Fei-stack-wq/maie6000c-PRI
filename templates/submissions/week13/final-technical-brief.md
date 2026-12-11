# Final Technical Brief and Postmortem

**Project:** ReviewLens — Product Review Analysis & Issue Discovery

**Team members:** FEI, Wenxiang; XIANG, Ke; XU, Chao; ZHANG, Mingyang

**Prepared:** 11 December 2026

**Code baseline:** [`652c06782315d43e7c5769b3b48a8e5b1b15e54e`](https://github.com/Fei-stack-wq/maie6000c-PRI/commit/652c06782315d43e7c5769b3b48a8e5b1b15e54e)

The `w13-final` tag still identifies this assessment baseline. Before this report was uploaded, `main` had advanced to `d6e3abc`; its five additional commits only removed obsolete templates, leaving application code and tests unchanged. This report is a later addition and is not contained in that existing tagged snapshot. Known defects and release limitations are assessed below.

## 1. Executive summary

ReviewLens helps staff turn product reviews into concrete, traceable issue groups. Users upload reviews, inspect model findings and their original evidence, correct assignments, and follow issues through confirmation, resolution and reopening. The delivered local application combines a bilingual browser workbench, FastAPI, a database-backed Worker, model extraction, local semantic grouping and PostgreSQL persistence.

Our main engineering achievement is connecting analysis to a persistent review workflow. Model output, quoted evidence and human decisions are separate records. A background rerun must not silently replace an explicit human decision, and accepting a review's association does not automatically resolve the underlying issue.

The baseline's GitHub CI passed **474 Python tests and 26 frontend tests**, including the configured PostgreSQL checks and migration steps. A separate, earlier grouping experiment reported **76.92% accuracy on 39 test pairs**. These measure different things: software behavior and a limited similarity task. Neither proves reliable interpretation of all customer reviews. Four documented defects, limited quality evaluation and incomplete release rehearsal remain material constraints. [CI evidence][ci] and [grouping evaluation notes][eval-notes] support these distinctions.

## 2. Final architecture summary

### 2.1 Components and deployment

| Component | Responsibility |
| --- | --- |
| Browser workbench | Upload CSV files; display progress, comments, evidence and groups; collect review decisions and batch-management actions. |
| FastAPI service | Validate input, expose queries and write APIs, enforce configured account permissions, and serve the frontend. |
| PostgreSQL | Persist upload snapshots, comments, jobs, analysis attempts, issue links and review history. |
| Worker | Claim pending jobs, call analysis services, validate results, recover expired claims and commit results safely. |
| AI service | Extract structured issues through a configured hosted model or marked rule fallback; provide local MiniLM grouping suggestions. |

```mermaid
flowchart LR
    UI[Browser workbench] --> API[FastAPI]
    API --> DB[(PostgreSQL)]
    DB --> W[Worker claims saved jobs]
    W --> AI[AI service: extraction and grouping]
    AI --> LLM[Configured hosted model]
    LLM --> AI
    AI --> V[Worker validates evidence and saves results]
    V --> DB
    DB --> API
    API --> UI
    UI --> R[Review and follow-up APIs]
    R --> DB
```

The AI service contains the local embedding model; grouping does not require a second hosted-model call. Docker Compose starts four core services: database, API, Worker and AI. The API applies Alembic migrations through `20261126_0010` and runs legacy-group repair before serving the workbench. Database storage uses a named volume. The PowerShell launcher builds and starts the stack; the normal browser entry is `http://localhost:8000/ui/`. Health checks order startup, while structured logs and Prometheus metrics expose requests, job events and latency. A healthy process alone does not establish successful model inference or correct business behavior. [Deployment and operating instructions][operations]

### 2.2 One review through the system

1. **Import and persist.** The API validates CSV/JSON input and records row errors. Accepted comments and jobs are saved transactionally. Upload occurrences are batch-scoped: a new intentional upload should preserve an independent snapshot, while replaying an identical request with the same idempotency key returns the existing batch. The frontend's deliberate-repeat-upload defect is discussed in Section 6.
2. **Process asynchronously.** The Worker claims a due job and records ownership and lease information. Model calls occur outside the result-writing transaction. Before saving, it checks claim validity, source state and batch state, preventing stale replies from overwriting newer or cancelled work. This protects database writes; it does not guarantee exactly-once external model calls.
3. **Validate and group.** The Worker validates output structure and categories, then locates quoted evidence in the source text. Unsupported quotations are excluded and the verdict becomes uncertain. Grouping candidates stay within the same batch, platform, store, product and category; sharing a category alone is insufficient to establish the same problem.
4. **Review and follow up.** Staff inspect source text, accept or reject associations, revise decisions, add evidence, reassign groups, and merge or split groups. Issue-level actions separately confirm, follow up, resolve, dismiss or reopen an issue. Version tokens, ordered locks and idempotent receipts protect writes; decisions and audit snapshots commit together. Changed source evidence can require explicit rechecking.

Stopping a batch retains completed results and cancels unfinished work. Trash hides that batch; restore does not resume cancelled tasks. Permanent deletion is separate. In session mode, reviewers can write and viewers can read. The default demo identity also writes real records; it is not a production access policy. The current workspace has no per-store account isolation. [Architecture][architecture], [data model][models] and [human-review contracts][human-review] describe these boundaries.

## 3. AI component in workflow context

### 3.1 Extraction and evidence

The hosted extractor receives review text, instructions and controlled category definitions. It returns `has_issue` (`yes`, `no` or `unknown`) and issues containing a category, short description, verbatim evidence and optional confidence. The five categories are quality, delivery, not as described, user experience and other. At most one issue per category is currently extracted from each review, so multiple distinct faults in the same category can be missed.

The provider and model are configurable through the ignored local environment file. Default extraction is heuristic: launching Docker is not evidence that the hosted model was used. With a configured provider, expected failures receive at most three model attempts before marked rule fallback; missing configuration falls back immediately. These attempts are separate from Worker job retries. Saved records retain model/prompt/category versions, input hashes, output, source, fallback information and latency. [Extractor][llm], [fallback implementation][ai-main] and [Worker validation][validation]

Exact quotation matching establishes that evidence exists in the review, not that its interpretation or category is correct. We retain human correction for that reason. Review text may itself contain personal information; automatic redaction is not implemented, even though internal record IDs are not added to the provider's messages.

### 3.2 Grouping and adoption

The local model is `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`. It compares issue descriptions with candidate groups. The configured main threshold is `0.35`, the high threshold is `0.55`, and the top-two margin is `0.08`. Intermediate matches require substantive token overlap; known incompatible failures are excluded. Close competing matches remain subject to human review. If grouping is unavailable, the Worker reuses an exact-title group or creates a pending group instead of merging every issue in a category. [Grouping implementation][grouping]

Suggesting a group and automatically accepting an association are different decisions. Automatic adoption requires LLM provenance, verified evidence, confidence of at least `0.9`, consistent recognized problem/category cues, and no ambiguity or fallback flag. Linking an existing group also requires similarity of at least `0.8`. These are operational gates, not calibrated probabilities of correctness. Human changes remain separately identified and protected. [Adoption policy][classification]

## 4. Evidence-based evaluation

### 4.1 Software behavior and integration

| Evidence | Observed or recorded result | What it supports and what it does not |
| --- | --- | --- |
| GitHub Actions for baseline `652c067`, run `46011303439` | Logs show **474 passed**, two warnings, and **26 frontend tests passed**, zero frontend failures or skips. Ruff, schema upgrade, downgrade/upgrade and `alembic check` steps succeeded. | Direct evidence for the committed automated suite under CI's Python 3.11, Node 22 and PostgreSQL configuration. It does not exercise every browser action or establish live-provider accuracy. |
| Integration record dated 27 November | Reports a restored copy of 121 reviews upgraded from schema `0006` to `0010`, preservation checks, browser checks and three real-model examples. | Historical integration evidence from the recorded environment; these deployment and live-provider checks were not rerun while writing this brief. |
| Earlier independent review of `312cf4c` | Records 433 Python passes, 41 PostgreSQL-specific skips and 26 frontend passes, plus four reproduced defects. | A distinct review with a narrower database environment. Its skipped cases must not be represented as passing in that review. |
| Report-preparation checks | Inspected baseline CI logs and source changes; audited evaluation-file counts and overlap; directly reproduced the positive-review rule failure. | Additional checks of the report's claims. No new full deployment, MiniLM inference run or hosted-model benchmark is claimed. |

Sources: [CI job and logs][ci], [integration verification][integration-record], [earlier review and defect record][milestone-record], and the accompanying [report evidence record][report-evidence].

The three historical live-model examples were two clear faults automatically assigned and one uncertain size complaint left pending. They demonstrate specific paths through HTTP, Worker and persistence, not a three-sample accuracy benchmark. No measured production throughput, representative end-to-end extraction accuracy or per-review cost benchmark is established by these records.

### 4.2 Recorded semantic-grouping experiment

The 22 November experiment built 130 issue-description pairs from a repository pool of 100 source reviews across six product identifiers. The cached extraction model was `gemini-2.5-flash-lite`; the grouping model was MiniLM. Labels primarily follow source-review cluster IDs, with two documented manual relabels. Thresholds were selected on 91 calibration pairs, with 39 pairs reserved for the reported test result.

| Recorded split | Pairs | Accuracy | Precision | Recall | F1 | False merges / false splits |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Calibration | 91 | 83.52% | 81.63% | 86.96% | 84.21% | 9 / 6 |
| Test | 39 | 76.92% | 82.35% | 70.00% | 75.68% | 3 / 6 |

Here a positive prediction means “link these two descriptions to the same group.” The test set contains 20 positive and 19 negative labels. Its recorded errors imply 14 true positives and 16 true negatives: 30 of 39 pairs correct. False merges combine distinct problems; false splits fragment a recurring problem. These figures are taken from the [evaluation notes][eval-notes], not a fresh model run during report preparation.

Four limitations materially restrict the conclusion:

- **The test is held out by pair, not by source review.** Our file audit found no overlapping pair IDs, but **49 source-review IDs occur in both calibration and test**. All six product identifiers occur in both. This does not establish generalization to unseen reviews or products.
- **Independent label agreement is incomplete.** All 130 pairs are marked reviewed, but the builder's `--auto-review` option can set this status from source-cluster labels. All 20 second-annotator fields remain unfilled; no inter-annotator agreement result is available.
- **This is a single-candidate pair task.** The evaluator presents one existing group per pair, so it does not validate top-two ambiguity handling or final multi-group assignments. Extraction failures and the human workflow are outside its accuracy measure.
- **The runtime changed afterward.** Grouping and extraction logic were modified in `312cf4c` after the November experiment, including incompatibility checks and review handling. The recorded score is a historical baseline, not a verified score for the final integrated policy.

The recorded alias-cluster experiment was removed because it encoded dataset-specific shortcuts. We do not use its higher score as a delivery result. The next quality evaluation should use new, independently labelled reviews, disjoint source/product splits and the exact final code revision. [Evaluation data][eval-data], [pair builder][pair-builder] and [scoring script][eval-script]

## 5. Trade-off analysis

| Decision | Benefit | Cost or limitation |
| --- | --- | --- |
| PostgreSQL, SQLAlchemy and Alembic | Transactions, relational constraints, durable history and explicit concurrency control fit the workflow. | A database service, backups and migrations need maintenance. SQLite tests cannot replace PostgreSQL locking tests. |
| Database-backed Worker instead of request-time analysis or an extra broker | Uploads return before model processing; ingestion and task creation are atomic without Redis/RabbitMQ. | Polling and shared locks consume database capacity. A crash can repeat a provider request and its cost. |
| Hosted extraction plus local MiniLM grouping | Separates language extraction from matching and avoids another hosted request for each grouping decision. | Extraction depends on provider/network availability; local embeddings require downloads and memory. |
| Explicit fallback and review gates | Work can continue without hiding that the model failed; people can correct uncertain or wrong output. | Rules have lower coverage and false positives. More pending cases increase review effort. |
| Independent batch snapshots and audit history | Repeated imports remain traceable, and later work can preserve earlier decisions. | Extra storage and repeated analysis; batch lifecycle and historical migration become more complex. |
| Docker Compose for local delivery | One definition captures the four services, networking and persistent storage. | Initial builds need resources and downloads. Startup repair can block the API, and this is not a high-availability deployment. |

These choices are documented in [ADR 001][adr1], [ADR 002][adr2], [ADR 003][adr3] and [ADR 004][adr4]. Their value is conditional on the current course-scale workload; no measured load result justifies a scalability claim.

## 6. Postmortem reflection

### 6.1 What changed during the semester

| Stage | Change and engineering consequence |
| --- | --- |
| Week 04 proposal | The original subject was an AI Startup Pitch Feedback Assistant. The final project changed to product-review issue discovery, retaining the API/Worker/database structure but replacing the domain, categories and outputs. |
| Week 07 milestone | A separate bilingual demo exercised persistent ingestion, rule analysis, job retries and failure paths. It demonstrated the processing chain, while the product frontend still contained mock interactions. |
| November development | Hosted extraction, audited human review, named roles and local semantic grouping extended that chain. Explicit evidence, versioning and human ownership became necessary integration contracts. |
| Final integration | The live bilingual workbench added independent batch occurrences, stop/trash/restore behavior and separate automatic/human assignment states. These improvements exposed interactions that individual feature tests had not covered. |

Sources: [historical Week 04 proposal][week4], [milestone history][progress] and [integration record][integration-record]. The old pitch proposal and standalone midterm demo are historical artifacts, not descriptions of the delivered product.

Module responsibilities covered ingestion, background processing, analysis and interface/review. Task pickup was flexible: members could continue work on a separate branch when available and review another branch's changes. This helped work continue, but shared schemas and state transitions required coordination. Our lesson is to define integration contracts clearly even when implementation ownership changes; commit counts alone are not a measure of equal effort. [Module boundaries][team]

### 6.2 Failures and unresolved defects

The earlier independent review documented the following cases. A comparison from `312cf4c` to the assessed baseline shows only CI/documentation changes, so there is no intervening implementation fix. We reproduced the fourth case again during report preparation; the other three remain documented reproductions, not newly rerun diagnostics.

| Known defect | Trigger and impact | Required correction or lesson |
| --- | --- | --- |
| Legacy repair can block startup | Two links for one comment normalize into one target group and violate the unique comment/group constraint. Repair runs before API startup. | Reconcile collisions transactionally, preserve evidence/history and add a legacy-data regression before relying on startup repair. |
| A new deliberate upload can return an old batch | The browser retains the request key for identical file/name/platform content throughout the session, including after stop or trash. | Separate a new user action from a transport retry; issue a fresh key for a new upload while retaining retry protection. |
| Restored groups can reject valid follow-up | A group with an analyzed comment and a manually linked failed comment can have different visible and locked evidence sets after trash/restore, repeatedly returning `409 issue_changed`. | Align lifecycle visibility and concurrency checks; test the combined restore/manual-evidence path. |
| Chinese rule fallback flags a positive review | “质量很好，物流很快，穿着很舒适。” produces `has_issue=yes` with quality, logistics and usability issues. | Keyword presence is not complaint understanding. Add positive/negative contrast cases and contextual checks; keep fallback visibly marked. |

The fourth example is especially instructive: every quotation can exist in the source while the conclusion is wrong. Evidence validation and semantic evaluation therefore need separate checks. Likewise, a green suite did not expose every composition of individually supported features. The next tests should target these interactions rather than only adding more normal-path examples. [Defect record][milestone-record] and [current evidence check][report-evidence]

Other unfinished scope includes representative extraction evaluation, real-platform ingestion adapters, operator-triggered replay of terminal failed jobs, privacy redaction and production deployment validation. Rule fallback still has language/coverage limits, extraction permits one issue per category, and the shared workspace lacks per-store authorization. These are boundaries of the delivered implementation, not completed features.

## 7. Next steps

1. **Resolve the four known defects.** Add committed regression cases for each trigger, then repeat the automated suite and affected browser/lifecycle paths. Passing existing tests alone is insufficient acceptance.
2. **Rehearse the integrated release.** Start from a clean environment, migrate a backed-up existing database, exercise upload → analysis → review → follow-up, and verify restart persistence with the data volume retained. Record real extraction source and embedding backend, including fallback demonstrations.
3. **Rebuild the quality evaluation.** Complete independent annotation; split by source review and product; freeze the code, prompts and thresholds; then evaluate extraction, evidence, grouping and automatic adoption separately. Include Chinese positive reviews, negation, ambiguous complaints and multiple same-category problems. Measure review workload, latency and cost as well as accuracy.
4. **Finish the submission snapshot.** Confirm that the report and evidence are present in the team's agreed submission commit, and resolve the existing `w13-final` tag through the team's release process. Verify that the published tagged version actually contains the report before submitting its location in Canvas. Tag existence alone is not evidence of release readiness.

Platform adapters, manual failed-job replay and higher-scale queue design should follow measured user and operational needs rather than expanding scope before these acceptance gaps are closed.

## 8. AI Use Statement

ChatGPT and Codex assisted with code scaffolding, implementation support, tests and documentation. For this brief, Codex inspected the repository, retrieved baseline CI results, audited evaluation files, ran the isolated rule-extraction example, and drafted and revised the text. The product's hosted extractor and MiniLM grouping model are separate from these development tools.

Claims were checked against versioned code, CI logs and committed records. This process corrected stale submission-status assumptions, separated historical model scores from current runtime claims, and identified source-review overlap and incomplete second annotation. We excluded unsupported interpretations such as “all tests passing means no defects” and “the grouping score is overall AI accuracy.” Full deployment, live-provider inference and MiniLM scoring were not repeated for this report. The recorded checks were AI-assisted and do not imply that every team member independently performed them.

[ci]: https://github.com/Fei-stack-wq/maie6000c-PRI/actions/runs/46011303439/job/140547198448
[architecture]: ../../../docs/architecture.md
[operations]: ../../../docs/operations.md
[models]: ../../../services/common/models.py
[human-review]: ../../../docs/human-review.md
[llm]: ../../../services/ai/app/llm.py
[ai-main]: ../../../services/ai/app/main.py
[validation]: ../../../services/worker/app/analysis.py
[grouping]: ../../../services/ai/app/grouping.py
[classification]: ../../../services/common/classification.py
[integration-record]: ../../../docs/integrate-v1-verification.md
[milestone-record]: README.md
[report-evidence]: assets/report-evidence.json
[eval-notes]: ../../../data/grouping_eval/EVAL_NOTES.md
[eval-data]: ../../../data/grouping_eval/
[pair-builder]: ../../../scripts/build_grouping_pairs_from_llm.py
[eval-script]: ../../../scripts/eval_grouping.py
[adr1]: ../../../docs/adrs/001-database-choice.md
[adr2]: ../../../docs/adrs/002-background-processing.md
[adr3]: ../../../docs/adrs/003-ai-integration.md
[adr4]: ../../../docs/adrs/004-local-deployment.md
[week4]: ../week04/README.md
[progress]: ../../../docs/progress.md
[team]: ../../../docs/team-division.md
