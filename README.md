# paper-to-zh-html

**把学术论文 PDF 整理成可离线打开的中文精读版。** 跟着章节目录读正文，展开图解和附录提示词，看到关键结果时可以回到原论文对应页。

Turn a research PDF into one offline HTML reading edition, with embedded figures, readable tables and links back to the source PDF. Chinese by default. You can also request a different language or keep the paper in English.

[快速开始](#quick-start) · [可重建的精读版](#rebuild) · [Skill 工作流](SKILL.md)

## 同一张图，两个阅读版本

下面是 **Reflexion 图 2**。左侧是原论文第 4 页局部，右侧是实际重建的 HTML 摘录。图和伪代码保留原样，中文题注、英文原题注、读图提示和原文页码集中在图旁。

| 原论文 PDF | 中文精读 HTML |
| --- | --- |
| [![Reflexion 原论文第 4 页局部，包含框架图、伪代码和英文题注](assets/demo/reflexion-pdf.webp)](https://arxiv.org/pdf/2303.11366v4#page=4) | [![Reflexion 中文阅读页局部，包含目录、双语题注和 PDF 页码链接](assets/demo/reflexion-html.webp)](assets/demo/reflexion-html.webp) |

示例来源：[Reflexion，Shinn 等，arXiv:2303.11366v4](https://arxiv.org/abs/2303.11366v4)。由独立章节源文件重建后的整篇样例约 **0.69 MB**，包含 7 张图、7 张表和 11 张可展开的附录卡片。

## 读起来有什么不同

- **看得清图表。** 保留图例、表头和结果高亮。宽表可独立滚动，适合带多组实验条件的结果表。
- **能追回原文。** 图表和公式可附原论文版本、PDF 页码和稳定锚点，原始题注可按需展开。
- **附录也好找。** 目录可折叠，原文提示词和案例可以展开。浏览器直接打开导出的 HTML 即可阅读。

<a id="quick-start"></a>

## 快速开始

需要 Python 3.10+。Node.js 用于可选的内联 JavaScript 语法检查。

```sh
git clone https://github.com/xiaojian-fei/paper-to-zh-html.git
cd paper-to-zh-html
python -m pip install -r requirements.txt
```

**让 Agent 整理论文**：把仓库放进 Agent 的技能目录，例如 Codex 的 `~/.agents/skills/paper-to-zh-html` 或 Claude Code 的 `~/.claude/skills/paper-to-zh-html`。在对话中指定 PDF，并说明需要整篇、选定章节还是同语言导读。例如：

> 把这篇论文整理成离线中文精读 HTML。保留原图和数值，图表附原文页码。译文和编者解读分开展示，重点核对实验结果及题注。

**使用 MCP**：让客户端以 stdio 启动 `python /absolute/path/to/paper-to-zh-html/scripts/mcp_server.py`。可参考 [Codex 配置](configs/codex.toml)、[通用 MCP 配置](configs/mcp_servers.json)和 [VS Code 配置](configs/vscode_mcp.json)。PDF 提取、裁图、构建与审计工具在本地运行，译稿由使用本技能的 Agent 编写和复核。

<a id="rebuild"></a>

## 可重建的精读版

用一份 JSON 构建稿记录论文版本和目录，把正文按节保存。之后补译一节、改一个题注或替换一张裁图，只需编辑对应文件再重建。已有单文件 JSON 构建稿仍可用。

```sh
python scripts/inspect_pdf.py --pdf paper.pdf --out work
python scripts/build_html.py --spec work/edition.json --out paper.html --review-out review.json
```

构建前先由 Agent 根据 PDF 和抽取素材编写 `edition.json` 及章节文件。详见 [构建稿示例](references/build-spec.md)和 [裁图指南](references/layout-and-cropping.md)。

**两个验收结果各有用途。** HTML 审计检查锚点、图片、表格结构和 CSP。复核清单记录题注完整性、统计口径、术语和主张强度等项目的人工或 Agent 原文对照结果，未填写的项显示为待复核。扫描版或文本层不完整的 PDF 需要额外核对。

[MIT License](LICENSE) 适用于本仓库代码。论文截图署名原作者。
