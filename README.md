# Document Intelligence Pipeline

Turns invoice text into validated, structured data and decides what is safe to approve automatically. Anything uncertain or inconsistent goes to a human review queue with the reasons spelled out.

The core idea: extraction is never trusted on its own. Every result is checked against business rules (the arithmetic has to add up) and a confidence gate before it is saved as approved.

```
document text
  -> extract fields + per-field confidence     (extractors.py: rules, or Claude)
  -> validate against the Invoice schema       (schema.py, validation.py)
       required fields, line-item math, subtotal + tax = total, date sanity
  -> route                                     (routing.py)
       valid and confident  -> auto_approved
       anything else        -> needs_review, with reasons
  -> duplicate check, then save                (pipeline.py, store.py)
  -> reviewer approves, corrects or rejects    (corrections are re-validated)
```

## Run it

```bash
pip install -r requirements.txt
python -m pytest                                  # 37 tests, plus 1 API test when FastAPI is installed
python -m docintel.evaluate                       # accuracy and routing on the sample invoices

python -m docintel process samples/invoices/*.txt # extract and route
python -m docintel review list                    # what needs a human
python -m docintel review correct <id> --reviewer asha --set invoice_number=OE-77
```

HTTP API and database:

```bash
uvicorn docintel.api:app --reload                 # SQLite by default, docs at /docs
docker compose up --build                         # API + PostgreSQL
```

| Endpoint | Purpose |
|---|---|
| `POST /documents` | Submit `{filename, text}`; returns status and reasons |
| `GET /documents?status=needs_review` | The review queue |
| `GET /documents/{id}` | One document with extracted fields and confidences |
| `POST /documents/{id}/approve`, `/reject`, `/correct` | Reviewer actions. A correction that does not validate returns 422 with the errors. |

Optional Claude extraction for messy layouts: set `EXTRACTOR=claude` and `ANTHROPIC_API_KEY`. The document is sent inside `<document>` tags and the model is told to treat it as untrusted data. Even so, an injected instruction cannot skip the validation and routing steps, and a test covers that.

## Results

Measured on the 8 sample invoices in `samples/` with the rule-based extractor:

| Metric | Value |
|---|---|
| Field recall | 0.96 |
| Field precision | 0.98 |
| Routing accuracy | 1.00 (8 of 8) |
| Auto-approved / sent to review | 5 / 3 |
| Wrong auto-approvals | 0 |

The three review cases are an invoice whose total does not equal subtotal plus tax, an invoice with no invoice number, and a noisy scan with an ambiguous date. Reasons for each appear in the review queue.

**Read these numbers with care.** I wrote the sample invoices and the extractor together, so this shows the pipeline behaves as designed, not that it generalises. For a real claim, label a few hundred of your own documents and re-run `python -m docintel.evaluate`. The number to watch is wrong auto-approvals, which should stay at zero.

## Design choices

- **Confidence plus validation.** Confidence catches uncertain reads. Validation catches confident but wrong values. Either one sends a document to review.
- **Ambiguous dates are flagged.** `05/03/2026` could be 5 March or 3 May, so it scores 0.5 and goes to a person.
- **Exact money arithmetic.** `Decimal` throughout, with a one-cent tolerance for rounding.
- **Duplicate detection.** The same vendor and invoice number seen twice sends the second to review.
- **One SQL implementation for two databases.** `SQLiteStore` for local use and `PostgresStore` for deployment share the same code.

## Limitations

- Only invoices are implemented. Contracts would need a new schema and extractor.
- Input is plain text. For PDFs or scans, add a text or OCR step in front (for example pypdf or an OCR engine).
- The rule extractor knows only the layouts in `extractors.py`. Claude extraction handles variety but costs money and needs the same validation safety net.
- **Not exercised in my sandbox:** the FastAPI layer (the API test is skipped where FastAPI is missing and runs in the included CI workflow), the PostgreSQL store, and the Docker build. The Claude extractor is tested with a mocked HTTP call. Run `docker compose up --build` once yourself and check `/docs` before putting these in a demo.
- The Compose file uses a development-only database password default. Set `POSTGRES_PASSWORD` for anything real.

## Layout

```
docintel/    schema, extractors, validation, routing, store, pipeline, api, cli, evaluate
samples/     8 invoices and their ground truth
tests/       37 tests
Dockerfile, docker-compose.yml, .github/workflows/ci.yml
```
