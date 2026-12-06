# Evaluation Methodology & Actual Results

## Methodology

The evaluation suite assesses retrieval quality, answer grounding, citation accuracy, and latency over a reproducible 10-case English & Indonesian dataset (`evaluation/dataset.json`) across 4 domain documents (`evaluation/documents/`):

- `hr_policy_en.md` (English HR & equipment allowances)
- `kebijakan_cuti_id.md` (Indonesian leave policy / Pasal 12)
- `incident_runbook.md` (exact error codes `ERR-4092`, `ERR-5018`, HTTP `429`)
- `security_guidelines.md` (Argon2id, untrusted document handling)
- Plus 1 out-of-scope query (`eval-10`) testing whether the system abstains rather than fabricating answers/citations.

### Metrics Measured (`backend/app/services/evaluation_service.py`)

- **Context Precision**: Fraction of top-K retrieved chunks matching expected source filenames and evidence terms.
- **Context Recall**: Fraction of expected evidence terms covered across retrieved chunks.
- **Faithfulness**: Proportion of answer content tokens grounded in retrieved context (or `1.0` when properly abstaining on out-of-scope queries).
- **Answer Relevancy**: Coverage of reference answer key concepts in the generated answer.
- **Citation Correctness**: Fraction of returned citations that resolve to real stored DB chunks and match expected source documents.
- **Retrieval & End-to-End Latency**: Wall-clock execution time in milliseconds.

## Actual Recorded Results

Executed with `python scripts/evaluate_rag.py --provider deterministic` (`top_k=3`, saved in `docs/evaluation_results.json`):

| Variant | Context Precision | Context Recall | Faithfulness | Answer Relevancy | Citation Correctness | Retrieval Latency (ms) | E2E Latency (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Baseline (`vector`, threshold=0.0) | 0.300 | 0.900 | 0.900 | 0.798 | 0.567 | 5.29 | 9.86 |
| Hybrid + Rerank (threshold=0.0) | 0.300 | 0.900 | 0.900 | 0.798 | 0.633 | 8.03 | 12.20 |
| Hybrid + Rerank (calibrated threshold=0.20) | 0.300 | 0.900 | 0.900 | 0.798 | **0.667** | 8.07 | 12.85 |

### Reproducing Locally

Offline deterministic mode:

```bash
backend\.venv\Scripts\python scripts\evaluate_rag.py --provider deterministic
```

Live model mode (requires a configured OpenAI-compatible API key in `.env`):

```bash
backend\.venv\Scripts\python scripts\evaluate_rag.py --provider live
```
