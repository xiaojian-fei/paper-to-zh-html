# Build and revise an edition

Keep the build spec, section fragments, reviewed figure crops and source notes together. Keep the exported HTML next to the working folder or at the user’s requested destination. Relative resource paths are resolved from the main spec, regardless of the shell’s working directory.

## Generated translation draft

`inspect_pdf.py --draft full --skip-render` creates a ready-to-fill `edition.json`, `glossary.json`, immutable `original/sNNN.json` source files and editable `sections/sNNN.json` translations. Use `--draft quick` only for explicitly partial requests. Use `--draft deep` for a full teaching edition. Omitting `--draft` retains the original extraction-only behavior. The draft records the input PDF fingerprint, target language, section order and source checksums. Reuse the original directory for the same inputs. Keep these files private with the source paper.

1. Review `edition.json` section headings and page ranges. Extraction uses PDF text blocks in document order, matching top-level bookmarks and grouping short runs such as plot labels. Boundaries are tentative. Verify multi-column ordering and continuations. Never drop a mixed group merely because it is marked `short`.
2. Fill `glossary.json` once, e.g. `{"context":"同等成本下比较团队与独立运行。","terms":{"collective intelligence":"集体智能"}}`. Give each worker this context and any relevant adjacent paragraphs. Record preferred forms that apply throughout the paper. Handle abbreviations and exceptions in context.
3. Match each source row's `id`, `page`, `kind` and `text` to its empty slot in the paired section. Keep the IDs and edit the values only. Use a string for plain translated prose, an object with `text` and optional separate `note` for guided reading, and a string for a `heading` row (becomes the section title). Set a fragment's optional `title` for a section without a heading. Example fragment following translation:

```json
{
  "id": "s002",
  "translations": {
    "p0004": "摘要",
    "p0005": {"text": "同等成本下，团队得分提高了 2.98 个百分点 [1]。", "note": "此处比较的是绝对差值。"}
  }
}
```

4. For a figure, table, equation or custom layout, replace the corresponding value with `{"blocks":[...]}` using the structured blocks below. Place it once, ideally at the caption, and point other rows already represented by the same object to e.g. `{"covered_by":"fig-2"}`. If prose crosses a page or column, translate the joined sentence in the first row. Set the continuation to `{"covered_by":"p0005"}` using the actual earlier paragraph ID. The reader and the checks receive both source pieces. Use `sec-refs` or `sec-prompts` only after attaching those files and verifying completeness. Reserve `{"artifact":"page_number"}`, `running_header` and `running_footer` for confirmed page furniture. Review these decisions against the PDF. Check that split sentences, notes and caption text are preserved. Set top-level `title`, `hero`, `source`, `figs_dir`, `refs_json` and `prompts_json` as appropriate. Keep the original section list and source hashes.
5. `build_html.py --preview` shows completed paragraphs with a visible draft label. The progress count covers accounted extraction units, including artifacts. Use a separate output filename. On resume, read pending IDs by section from the build JSON. A final `full` or `deep` build rejects blank slots. A `quick` build permits blank slots and labels the selection. A title alone is insufficient for a final edition. Compare the extraction inventory with the paper for material absent from the text layer.
6. The result JSON and `--review-out` include `translation_flags` keyed by paragraph ID. Inspect differences in numbers, units, variable symbols, bracketed citations, figure/table references, glossary usage, unchanged text, and possible lost negation or qualification in Chinese. These are heuristic prompts for review. For example, spelling out a number may trigger a flag. An empty list cannot establish accuracy. Editorial notes do not count as translated claims.

Plain paragraphs in hand-written specs work too. Use e.g. `{"type":"paragraph","id":"p01","original":"Results [1].","translation":"结果 [1]。","source":{"page":2}}`. Both sides and the optional `note` are escaped automatically. The paragraph original opens independently of prompt cards. The toolbar can reveal all originals together. Numeric citations link to the corresponding entries when `refs_json` is present. Use only a verified public PDF URL for page links.

## Hand-written specs and structured blocks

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
