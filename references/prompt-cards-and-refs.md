# 附录提示词卡片化与参考文献抽取规范 (Prompts & References)

## 1. 系统提示与案例文本框提取原则

多智能体/Agent 基准论文通常在附录包含数十条完整英文系统提示模板（往往长达 10–25 页，以 LaTeX `tcolorbox` 或边框矩形渲染）。处理规则如下：

1. 使用 `extract_tables_and_boxes.py prompts --prefix "Figure H." ...` 自动定位紧邻标题框上方的封闭边框，导出保留缩进与换行的 JSON；
2. 每条提示渲染为 `.prompt-card`（参见 `scripts/html_theme.py` 中的 `prompt_card_html`）：
   - **顶部标题栏**：编号 + 目标语/双语标题 + 右侧条件/角色标签胶囊（如 `互斥 · Always Included / Defuser Only / Expert Only`）；
   - **上方摘要区**：用目标语言逐条提炼该模块生效条件、关键规则与防错禁令（例如：禁泄 SoM 标记、禁止用列表符号、防提前宣布胜利）；
   - **下方折叠原件区**：`<details class="orig-toggle">` 内嵌逐字原始语言文本 `<pre class="orig-pre">`，确保全量不丢一字，同时主阅读流紧凑清晰；顶部工具栏 `#toggle-orig` 按钮一键切换所有原件开合（通过 `target_lang` / `ui_labels` 自动本地化按钮文字）。

## 2. 防 HTML 标签误解析警告

大模型系统提示常包含大量形如 `<thought>`、`<thoughts>`、`<think>`、`<action>`、`<execution-feedback>` 的 XML 占位符标签：

- **必须对进入 `<pre class="orig-pre">` 与 `<code>` 的一切原文调用 `html.escape(text)`**。
- 在中文正文中提及标签名时也要显式写成 `&lt;thought&gt;`、`<action>` 等实体转义形式；完成生成后用 `audit_html.py` 验证 `STRAY_XML=[]`。

## 3. 参考文献抽取与可点击绑定

使用 `extract_tables_and_boxes.py refs` 按悬挂缩进阈值分组跨行参考文献条目：

- 自动剥离页眉页脚与页码行（如 `y < 48` 或 `y > page_h - 45`）；
- 自动拼接行尾连字符断词（`-` 接续下一行时去除连字符并紧密拼接，常见于长 URL 换行，如 `https://.../claude-son\nnet-4-6`）；
- 同步比对 PDF 页面 `page.get_links()` 超链接热区坐标，把真实完整的 DOI / arXiv / 官网 URI 绑定到每条文献末尾的 `[链接]` 按钮上。
