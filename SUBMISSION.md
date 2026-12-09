# SUBMISSION — 论文转学术 PPT（ppt-c7b80f0d）

作品：**`paper-to-academic-slides`**，一个把单篇论文转成"可讲、可核验、可编辑"学术汇报的 Skill。
提交包内只有文本文件（Skill 本体、脚本、模板、示例与说明），不含任何预制案例答案。

---

## 好任务：这道题解决什么真实问题，为什么值得做

科研里最浪费时间的动作之一，是把一篇自己已经读懂的论文重新做成分汇报。真正费时的不是排版，
而是**重构**：论文是连续叙述（一个问题、一套方法、若干组证据、一段讨论，可以来回翻页），
汇报是页级离散表达（一页一个主张，主张背后挂着某张图/某张表/某段结论，还要排得下、讲得通）。

现有工具的失败并不在"生成不出幻灯片"，而在生成了一份**看起来像 PPT、进不了真实科研流程**的东西：
摘要和正文按顺序贴进页面导致主线丢失；图表编号与正文引用错位，讲到第三页引用的是不存在的图；
示意图被当成实验数据；数值与单位在搬运中被改写；长句塞进窄框后溢出或被缩到看不清；模板的标题、
页脚、配色被覆盖；备注要么缺失，要么把页面文字再念一遍。

这些失败有一个共同点：**它们都是"不可核验"的失败**——观众无法在 30 秒内确认某一页的说法来自论文
的哪里。所以本题真正的价值不只是"自动生成 PPT"，而是让"论文 → 汇报"这条链路上每一步都留下可检查的
证据：这一页主张什么、依据论文的哪张图哪句话、版面上做了哪些妥协、导出后是否还站得住。
对研究者而言，这意味着可以放心地把机械劳动交出去；对评审而言，这意味着可以逐页核对而不是凭印象打分。

## 好作品：方案怎么用，关键流程、输入输出与适用条件

### 一句话

**模型只负责思考（主线、页级主张、证据指派、讲解备注），脚本负责排版、渲染与校验**，
两者之间用一个可检查的 `outline.json` 连接。

### 六个步骤（四个是机械步骤）

```bash
python scripts/extract_source.py --input /input --out /app/work      # 论文 -> source.json
#   ↓ 模型在这里写 outline.json：mainline + evidence[] + slides[]
python scripts/build_deck.py   --case ... --outline ... --source ... --out /app/work
python scripts/check_deck.py   --outline ... --source ... --case ... --layout ... --out /app/work/qa.json
python scripts/render_preview.py --deck /app/work/deck.pptx --out /app/work/preview
python scripts/make_result.py  --case /input/case.json --work /app/work --out /app/output
```

### 关键设计

| 设计 | 解决的失败模式 | 可核验的落点 |
|---|---|---|
| 先写 `mainline`（problem / gap / approach / key_evidence / conclusion / limitations）再写页 | 主线丢失、按段落搬运 | `outline.json → mainline`；页序是论证序，Related Work 最多一页 |
| 每页必须挂 ≥1 个 `evidence` id，每个 id 必须有 `locator` + 逐字 `verbatim` 引文 | 图表引用错位、张冠李戴 | `evidence_map.json` 每页记录 locator / page / 引文 / 是否在论文原文中找到 |
| 独立检查器重新推导：数字是否出现在论文里、locator 是否找得到、备注是否复读页面、页数与时长是否超限 | 数值被改写、备注缺失、超时 | `qa.json`，非零退出即必须改 `outline.json` 重跑 |
| 版面由代码按模板占位符排布，字体只在 `[min_pt, max_pt]` 内收缩，装不下就**报告**而不是硬塞 | 溢出、字号缩到看不清 | `layout_report.json → slides[*].all_fit`、`changes[]` |
| 打开案例给的模板，复用其版式，从 theme 部件读字体与配色，删除未编辑的起始页 | 模板标题/页脚/配色被覆盖 | `layout_report.json → deck_origin / theme` |
| 备注分 `transition` / `emphasis` / `backup` 三段，与页面文本分开生成并检查重叠率 | 备注复读页面 | `qa.json → issues[check=notes]` |
| 导出：优先 `soffice → PDF → PNG`；没有渲染器时生成**明确标注**的版面示意图，并在 `uncertainty` 里说明 | 导出后字体/版面崩坏、却声称没问题 | `preview_meta.json`、`result.json.uncertainty` |
| `result.json` 按 case 的 `output_contract` 逐字段生成，填不满的留在 `unresolved_fields` | 契约字段静默丢失 | `result.json → unresolved_fields` |

### 适用条件

- 输入：单篇论文 PDF（有文本层）、DOCX、TXT/MD；可选 `.pptx` 模板或起始稿。
- 环境：Python 3.9+、`python-pptx`、`PyMuPDF`、`Pillow`；LibreOffice 可选（仅影响预览是否为真实 Office 渲染）。
- 无网络、无 API key、运行期不下载任何东西。
- 不适用：需要重新绘制科学图的场合；无文本层且无 OCR 工具的扫描件（会如实报告为 partial）。

### 异常处理（题面点名的六种情形）

图表无法提取 → 保留该页，写明"图未提取"并回指原文位置；公式为图片 → 按文字引用并在备注里说明；
PDF 加密 → 尝试 case 提供的口令，失败即 partial；模板占位符不足 → 用其 blank 版式并记录替换；
字体缺失 → 由 theme 继承，缺失时回退到内置学术主题；页数超限 → 删页而不是缩字号。
`python-pptx` 缺失时自动改用自带的极简 OOXML 写入器，仍然产出可打开、可编辑的 `.pptx`。

## 好效果：有无对比，效果如何

### 已做的对照（本地，可复跑）

用一篇合成的 2 页论文（含 1 张图、1 张表、若干数字）跑通全链路，并做了**注入错误**的反向实验：

| 注入的错误 | 检查器结果 |
|---|---|
| 把表格里的 `70.9` 改成 `75.9` | `QA_NEEDS_FIX`，`numeric_fidelity`：`'75.9' not found in paper text` |
| 把某页证据指向不存在的 `Figure 9` | `QA_NEEDS_FIX`，`evidence`：`locator 'Figure 9' not found` |
| 备注改成复述页面文字 | `QA_NEEDS_FIX`，`notes`：`100% of the note's words already appear on the slide` |
| 备注漏写 `emphasis` 字段 | `QA_NEEDS_FIX`，`notes`：`notes lack emphasis` |

也就是说，题面点名的"数值被改写""图表引用错位""备注复读页面"这三类错误，在本方案里**会在交付前被拦住**，
而不是留给观众发现。正常路径下同一份输入产出 `QA_PASS`、5 页、9 个数字全部命中论文、5 条证据全部可定位、
备注零复读。

### 关于平台三案例的对照

本题的使用增益由平台用"不加载 Skill 的基础 Agent"与"加载本 Skill 的 Agent"在同一案例、同一模板、
同一页数上限下运行并比较，**该对照由平台生成，参赛者不提供、也不应该自称其结果**。本提交不虚构任何
基准分数；`SUBMISSION.md` 与 `result.json` 中只陈述本地可复跑的事实。

可以预期的增益来源（也是设计意图）：基础 Agent 通常把排版和内容混在一次生成里，模型在排版时顺手
"补全"数字与图号；本方案把这两件事彻底分开，并用独立检查器把"改写数值""引用错位""备注复读"变成硬失败。
人工修改页数是否下降，取决于案例难度，但**需要人工修改的页**会集中在 `qa.json` 里逐条列出，而不是散落在
整份稿子里。

### 已知不足（如实说明）

- 检查器验证的是"对论文是否忠实"，不验证论文本身的科学正确性，也不评价版面美观。
- 没有渲染器时，预览是版面示意图而非 Office 渲染，这一点会写进 `uncertainty`，不冒充。
- 图表提取依赖 PDF 内嵌图像对象；纯矢量图会退化为"论文该页图区裁切"，并在图注中标注。
- 尚未在真实会议模板（如 IEEE / ACM 官方母版）上做过大规模回归，模板兼容性以"复用其版式 + 继承 theme"
  为策略，遇到极端母版会记录 `template_unreadable` 并回退。

---

## 提交物清单

| 文件 | 说明 |
|---|---|
| `SKILL.md` | Skill 本体：触发条件、六步流程、硬规则、失败处理表、完成判据 |
| `scripts/*.py` | 提取 / 建版 / 校验 / 渲染 / 结果组装 / 极简 OOXML 回退 |
| `templates/outline_template.json` | 页级大纲模板（mainline + evidence + slides） |
| `reference/evidence_rules.md` | 证据与引用规则：locator 语法、引文、数字、归属 |
| `reference/page_allocation.md` | 5/10/20/45 分钟与短文的页数分配 |
| `reference/failures.md` | 七类失败模式与本方案的拦截位置 |
| `examples/` | 合成最小示例，**明确标注为示例**，非案例答案 |
| `README.md` | 使用与方法说明：依赖、输入输出、自查、对照方法、维护 |
| `GITHUB_URL.txt` | 本作品的公开仓库链接 |
