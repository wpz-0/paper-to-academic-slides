# 最小调用示例（EXAMPLE ONLY — 示例输出，非正式案例答案）

本目录的 `example_case.json` / `example_outline.json` 是**虚构的合成输入**，只用于说明接口形状。
它不是平台固定案例，也不是任何案例的预置答案。下面的"输出"是本地跑这份示例时真实产生的
结果**摘录**，用来让读者知道每个产物长什么样。

## 输入

```
input/
  paper.pdf        # 一篇 2 页的合成论文
  template.pptx    # 一个含母版/版式的模板
  case.json        # case_id / duration / max_slides / output_contract
```

## 调用

```bash
python scripts/extract_source.py --input input --out work
python scripts/build_deck.py   --case input/case.json --outline work/outline.json \
                               --source work/source.json --out work
python scripts/check_deck.py   --outline work/outline.json --source work/source.json \
                               --case input/case.json --layout work/layout_report.json --out work/qa.json
python scripts/render_preview.py --deck work/deck.pptx --out work/preview
python scripts/make_result.py --case input/case.json --work work --out output
```

## 输出（示例，实际运行真实产生）

```
EXTRACT_OK file=paper.pdf pages=2 chars=852 figures=1 numbers=14
BUILD_OK slides=5 origin=template
QA_PASS numbers=0/9 evidence=0/5 notes_repeat=0 issues=0
PREVIEW_layout_mockup_not_office_render files=5
RESULT_OK status=success required_fields=6 unresolved=0
```

`result.json` 摘录（示例）：

```json
{
  "editable_pptx": "/app/work/deck.pptx",
  "page_evidence_map": "/app/work/evidence_map.json",
  "rendered_pdf": "",
  "speaker_notes": "speaker notes written to the notes pane of every slide: transition, emphasis, backup evidence for Q&A, planned seconds",
  "qa_report": {"status": "pass", "summary": {"numbers_checked": 9, "numbers_bad": 0,
                 "evidence": 5, "evidence_bad": 0, "notes_repeat": 0, "issues": 0}},
  "status": "success",
  "case_id": "example-000"
}
```

注意 `rendered_pdf` 为空：这台机器上没有 LibreOffice，所以预览退化成**明确标注**的
Pillow 版面示意图，`result.json.uncertainty` 里写明了"不是 Office 渲染"。在有
LibreOffice 的评测环境里，同一份脚本会走 `soffice → PDF → PNG` 的真实渲染路径。

## 反向示例：检查器确实会拦住问题

把 `s04` 表格里的 `70.9` 改成 `75.9`，重新运行：

```
QA_NEEDS_FIX numbers=1/9 ...
issues: [{"slide": "s04", "check": "numeric_fidelity",
          "detail": "'75.9' not found in paper text - verify it is not a rewritten value"}]
```

把某页的 `evidence` 指向不存在的 `Figure 9`：

```
issues: [{"slide": "s03", "check": "evidence",
          "detail": "locator 'Figure 9' not found in extracted paper text"}]
```

这两条正是题面点名要防的"数值被改写"和"图表引用错位"。
