# Build and revise an edition

Keep the build spec, section fragments, reviewed figure crops and source notes together. Keep the exported HTML next to the working folder or at the user’s requested destination. Relative resource paths are resolved from the main spec, regardless of the shell’s working directory.

```text
work/
  edition.json
  sections/
    methods.json
  figures/
    figure_2.png
  review-status.json
```

Example `edition.json`:

```json
{
  "title": "论文精读版",
  "target_lang": "zh-CN",
  "source": {"pdf_url": "https://arxiv.org/pdf/2303.11366v4", "version": "arXiv v4"},
  "figs_dir": "figures",
  "optimize_images": true,
  "sections": [{"id": "sec-method", "title": "方法", "file": "sections/methods.json"}]
}
```

Example `sections/methods.json`:

```json
{
  "blocks": [
    {"type": "html", "content": "<p>正文段落。</p>"},
    {
      "type": "figure", "key": "figure_2", "fid": "fig-2",
      "caption": "图 2：Reflexion 的结构与强化算法。",
      "alt": "Actor、评估器、自我反思和记忆之间的信息流",
      "glossary": "编者注：长期记忆中保存的是反思文本。",
      "source": {"page": 4, "label": "Figure 2"}
    }
  ]
}
```

- `file` can also point to an HTML fragment. Inline sections remain supported. IDs must stay stable across revisions. Use **1-based PDF page positions**, which can differ from the printed page numbers. Pin the PDF version when possible and omit `pdf_url` when there is no confirmed public copy.
- For figures and tables, place the verified full original caption in `source.caption_original` for a collapsible comparison (the toggle label localizes automatically via `target_lang` / `ui_labels`). Put reader guidance in `glossary` or `notes_html`; set `"collapsible_glossary": true` on a figure block if you prefer a collapsed `<details>` glossary instead of the default expanded block.
- A `table` block accepts `id`, `caption`, `table_inner_html` (e.g. `<thead>…</thead><tbody>…</tbody>`), optional `notes_html`, `source`, and `scroll`. For wide tables, use `scroll: true` and mark eligible first-column body cells with `class="row-label"`. Leave merged group labels and ambiguous row spans alone.
- An `eq` block accepts `formula_html`, `num`, optional `id`, and `source`. A section can use its own `source` for its opening page. Custom Python builds can use the same helpers from `html_theme.py`.
- Use the JSON builder on trusted, locally authored HTML fragments only. Escape prompt examples and the paper's literal markup before inserting them. Missing named assets abort the build. Store raw unencoded URLs (not `&amp;`-escaped) in `source.pdf_url` and `refs.json`.
- Output paths (`--out` and `--review-out`) must not collide with `edition.json`, `review_status_file`, section files, `refs_json`, or `prompts_json`; collisions abort before writing.
- Compare the image contact sheet at reading zoom even when using `optimize_images`. The encoder only substitutes a smaller, lossless WebP after checking decoded pixels and retains PNG for images with color metadata.

```sh
python3 scripts/build_html.py --spec work/edition.json --out paper.html --review-out review.json
```

The review path above is relative to the spec. Set `review_status_file` in the spec to load a mapping such as:

```json
{
  "fig-2": {
    "revision": "<copy the revision from the generated report>",
    "checks": {
      "caption_complete": "pass",
      "metrics_and_denominators": "n/a",
      "terms_and_claim_strength": "pass",
      "editorial_notes_separate": "pass"
    },
    "note": "Verified the caption against PDF page 4."
  }
}
```

Record only checks actually completed against the PDF. Allowed values are `pass`, `revise`, and `n/a`. Omitted checks remain `pending`. A changed locator, caption, or associated content—including figure image bytes (`key`, SHA-256 digest, `alt`, `max_w`), equation `num`/`formula_html`, or table markup/scroll flag—resets the recorded checks to pending until the new revision is reviewed. The report records those decisions for each object with source metadata. It does not infer correctness from page numbers, content length, or the HTML audit.

For final verification, check that the source map covers the expected objects from the original PDF, inspect a representative wide table at a narrow viewport, and check that a direct link opens at the expected anchor. User requests for only selected sections should use the same format without claiming full paper coverage.
