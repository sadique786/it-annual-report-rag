# Contributing

Thanks for helping improve **IT Annual Report Analyst** (author: Sadique). This page explains how to propose a change. The [developer guide](docs/DEVELOPER_GUIDE.md) explains how the code works, and [Appendix A of the project documentation](docs/PROJECT_DOCUMENTATION.md#appendix-a-student-and-contributor-guidelines) lists the honesty rules every change must follow.

## Before you start

1. Open an issue that describes the bug or idea, so the work isn't duplicated.
2. Set up the project as in the [developer guide](docs/DEVELOPER_GUIDE.md#2-development-setup) and make sure `pytest -q` passes before you change anything.

## Making a change

1. Create a branch: `git checkout -b fix/short-description` or `feature/short-description`.
2. Keep the change focused on one thing.
3. Add or update a test in `tests/` for every bug fix and every new behaviour.
4. If you changed `src/textutil.py` or `src/ingest.py`, rebuild the index with `python src/build_index.py`.
5. If you changed retrieval, answering or refusals, compare `python eval/run_eval.py --split test` before and after, and put both numbers in the pull request. **Do not tune on the holdout split.**
6. If you changed `data/metrics.csv`, run `python scripts/verify_metrics.py`. Every row must pass.
7. Update the docs if behaviour, settings or commands changed, and add a line to [CHANGELOG.md](CHANGELOG.md).

## Checklist for a pull request

- [ ] `pytest -q` passes
- [ ] `python scripts/verify_metrics.py` passes
- [ ] Evaluation numbers before and after are in the description (if retrieval or answering changed)
- [ ] No API keys, `.env` files or PDFs are committed
- [ ] Docs and CHANGELOG updated
- [ ] Anything that didn't work is added to the README's "Record of failed attempts"

## Commit messages

Use the imperative mood and say what and why: `Add reranker to improve top-3 precision`, not `changes`.

## Code style

- Python 3.10+, with clear names and short functions.
- Each module keeps its top docstring up to date: it explains *why*, not just *what*.
- No numbers from the reports hard-coded in code. They belong in `data/metrics.csv` with a page and an exact quote.
