# AI Usage Notes

This project intentionally uses LLM assistance as leverage, as encouraged by the assignment.

What the LLM helped with:

- Breaking the ambiguous assignment into crawl, extract, validate, index, and answer stages.
- Designing a schema that preserves CCR hierarchy while allowing missing levels.
- Drafting robust retry/checkpoint/coverage patterns before implementation.
- Generating first-pass code and tests, then reviewing for idempotency and failure visibility.

Human ownership points to verify before submission:

- Run at least a smoke crawl and inspect the extracted Markdown for several titles.
- Replace the user agent contact string with your real email.
- Review `reports/coverage_report.md` honestly and call out any gaps in the README.
- Do not claim complete CCR coverage unless the report supports it.

