# Translation Fidelity, Learner Notes & Numerical Verification Guide

> Default target language is Simplified Chinese (`zh-CN`), but every rule below applies equally when translating into any other target language (`zh-TW`, `ja`, `ko`, `fr`, `de`, `es`, `pt`, `ru`, `ar`, ...) or when restructuring an English PDF into a same-language study edition (`target_lang="en"`).

## 1. Non-Negotiable Fidelity Red Lines

- **Never silently omit technical details**: Preserve exact model version strings, API providers, decoding temperatures (including ablations such as `T=0.0`), context window limits, image/resolution scaling constants, token/dollar cost ledgers, seed selection rules, failure-handling workarounds (e.g., pruning history after safety-filter 4XX errors), and all footnotes.
- **Preserve source terminology on first mention**: When translating across languages (e.g., `en -> zh-CN`, `ja`, `ko`, `fr`), introduce key concepts as `Target Term (Original Source Term, Abbr.)` on first appearance—for example, `自我反思（Reflexion）`—and keep stable abbreviations afterward. Use bilingual table headers or `title` tooltips with original column labels so readers can cross-reference the original paper and codebase.
- **Do not silently "fix" source discrepancies**: If a percentage quoted in the paper's prose differs slightly from an appendix table, reproduce **both** original numbers faithfully and document the discrepancy objectively inside an independent editorial `.note` box.

Write idiomatic sentences in the target language. Recover the subject across PDF line breaks and split long sentences at logical boundaries. Preserve the paper's comparison group, constraints, uncertainty, attribution and exceptions. For example, translate “may reduce cost under a fixed budget” as “在预算固定时，可能降低成本”. Keep “did not significantly improve” distinct from “significantly worsened”. Resolve pronouns across sections before polishing. When the source reports 2.98 percentage points but rounded table entries yield 2.97, keep 2.98 in the translation and explain the rounding difference separately. Check the opening and closing paragraphs of adjacent sections for duplication or lost qualifiers.

## 2. Learner-Friendly Pedagogical Notes (`.note` / `.fig-glossary`)

- Write for senior undergraduates and new researchers: explain the intuition and concrete input/output flow before unpacking formal notation or equations.
- **Strictly separate author claims from editorial commentary**: Place all intuitive analogies, cross-figure comparisons, and study tips inside `.note`, `.warn-box`, `.callout-box`, or figure-level `.fig-glossary` blocks—never blend editorial opinions into translated author prose.
- **Unpack dense equations**: Immediately after an `.eq-row` formula (e.g., objective functions, diversity metrics, reward/entropy definitions), add a concise plain-language breakdown explaining the physical meaning and value range of numerator, denominator, and key variables rather than merely restating symbol names.

## 3. Typography & Dark-Mode Safety

- **Dark-mode ink visibility**: Paper figures and micro-icons typically have dark strokes on white backgrounds and vanish under `[data-theme="dark"]` if placed on transparent surfaces. Keep `.fig-frame` and `.ico` wrapped on a solid `#ffffff` backing with a subtle border (handled automatically by `scripts/html_theme.py`).
- **Dollar signs vs. Markdown escapes**: In static HTML prose, write currency literally (`$14.99`, `~ $3,000`), never `\$14.99`. Backslash-escaped dollars print literal backslashes in HTML, trigger Python 3.12+ `SyntaxWarning`, and fail `audit_html.py` (`BACKSLASH_DOLLARS`).

## 4. Independent Source Review

- Verify figure and table captions sentence by sentence against the PDF, paying special attention to the lead summary sentence before `(a)/(b)` subfigure enumerations. In agent trajectory examples, distinguish environment observations, model reasoning, actions, and execution feedback clearly.
- When verifying statistics, state numerator, denominator, and conditioning event explicitly. Never conflate percentage points, relative gain, standard deviation, and variance. If an inconsistency in the source PDF is unexplained, state that it is unexplained.
- Log completed checks in `review-status.json` as specified in [build-spec.md](./build-spec.md). Passing `audit_html.py` certifies HTML structural integrity—not translation accuracy.
