# Layout Parsing, Precision Cropping & Visual QA Guide

## 1. Why Not Extract Figures with `page.get_images()` Alone?

Academic figures are frequently composed of **hybrid layers**:

- Raster bitmaps (screenshots, experimental photos) mixed with vector drawings (axes, arrows, legend boxes);
- Subfigure labels such as `(a)` and `(b)` or tick labels placed as PDF text objects outside any raster image stream.

Exporting raw streams via `get_images()` drops vector annotations, axes, and labels. Always render the target PDF bounding box with `page.get_pixmap(clip=rect, dpi=...)` so vector strokes, typography, and embedded bitmaps are composited losslessly into one crisp PNG.

## 2. Single-Column and Multi-Column Cropping Pitfalls

- **Column-aware ceiling detection & wide-figure fallback**: In two-column papers (ACL, NeurIPS, ICML, CVPR, IEEE), body prose or an earlier caption may sit above a left-column figure while unrelated text sits on the right. `crop_and_verify_assets.py auto` traces upward strictly within the figure's column coverage to find the nearest prose/caption line as `ceiling_y`, preventing opposite-column text from truncating single-column figures. If a full-width spanning figure sits above a short left/right-aligned caption (even when a small legend swatch lies inside the narrow column), the cropper automatically upgrades to `FULL` width without ever grabbing unrelated graphics from the opposite column. Text-only regions with zero graphics are skipped and written to `crop_report.json` under `skipped` / `needs_review` for manual verification.
- **Caption punctuation & naming**: `inspect_pdf.py` recognizes case-insensitive English caption keywords with colon, period, or dash delimiters—including tight dotted forms (`Fig.1.`) and continuations (`Figure 1 (continued):`) (`Figure 1:`, `figure 2:`, `FIG. 4B:`, `Table XL:`, `Fig. 1(a):`, `Table 2.`)—as well as CJK captions (`图 1：`, `图三：`, `图1.示例`, `表 2.`). Ambiguous prose-like lines are flagged with `needs_review: true` (checking horizontal column proximity so opposite-column graphics do not silence review flags). When duplicate caption IDs appear, `crop_and_verify_assets.py auto` disambiguates filenames automatically with page suffixes; `manifest` mode validates unique names, integer page bounds, finite coordinates, and non-empty page intersections before writing any PNG.
- **Leaked prose line above a figure**: When a PDF uses a smaller body font or tight spacing, tune `--body-min-pt` to match the paper's actual body font size (typically `9.5pt`–`10.9pt`; footnotes and tables are often `7.5pt`–`8.5pt`). If `_verify_sheet_*.png` shows a stray line of body text at the top edge, increase `y0` by `2pt`–`6pt` in `crop_manifest.json` and re-crop with `manifest` mode.
- **Rendered width vs. bitmap pixel dimensions**: When filtering inline icons vs. large figure panels, never filter by raw image pixel width (`im["width"] > 200`): a high-DPI tiny icon can be 300px wide internally while rendering at only `3pt`–`16pt` on the page. Always filter by rendered PDF width `(im["bbox"][2] - im["bbox"][0]) > threshold_pt`.

## 3. Resolution and File Size Strategy

- Default recommended resolution: `dpi=220` (~`3.06×` of 72 pt) for figures (or `scale=2.4–2.8` when targeting ~175–200 DPI); `scale=3.5–4.5` for micro-icons (`<=20pt`) to preserve sharp edges.
- Pass `--optimize-images` (or `"optimize_images": true` in `edition.json`) to substitute pixel-identical lossless WebP only when smaller than PNG and free of color-profile metadata.
- For massive appendices with dozens of dense screenshots where a single-file HTML would exceed ~25 MB, keep crisp lossless PNG/WebP for charts, equations, and text traces while optionally saving photographic figures as JPEG (`quality=90`); `load_b64_dir` automatically embeds `.png`, `.jpg`, `.jpeg`, and `.webp` files with their matching MIME types and raises an explicit error if two files share the same stem across different extensions (e.g., `figure_1.png` and `figure_1.webp`).

## 4. Recovering Micro-Level Table Visual Cues

Run `extract_tables_and_boxes.py tables` to recover PDF vector styling lost by plain text extraction:

- `B`: Bold font spans (top-1 scores, group headers);
- `U`: Thin horizontal vector rules directly beneath numbers (e.g., second-best or statistically significant underlines);
- `HL(r,g,b)`: Pastel yellow/blue/tinted highlight fill rectangles behind cells;
- `~`: Muted low-contrast grey placeholder values (e.g., `0.0`);
- `▲` / `▼`: Vector delta triangles beside numbers (orientation inferred from vertex `y` coordinates);
- `✓` / `✗` / `⏱`: Small vector status badges inside table cells.
