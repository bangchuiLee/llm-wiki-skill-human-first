# 文件导入：从原件到可回溯的阅读卡

保留外部原件，只把完整派生文本放进 `raw/`。转换用于阅读与知识整理；页码、表格和版式有正式交付要求时，继续使用原生文档工具核验。

## 先复用已安装能力

先查项目记录和实际解释器，不因当前 `python` 缺包就重新安装。分别验证 `python --version`、`python -c "import pypdf; print(pypdf.__version__)"` 与 Office 转换程序的版本。已有可用 Python、LibreOffice 或原生工具可以通过绝对路径调用，无需复制或重装。机器路径只记在使用项目中，不写进公开 Skill。

| 输入 | 默认提取 | 定位与限制 |
|---|---|---|
| DOCX | 标准库读取 OOXML 段落与表格 | Word body block 编号与引文；不是渲染页码，图片、批注、修订、文本框和复杂布局须回看原件 |
| PPTX | 依 presentation 顺序读取幻灯片文字 | Slide 1 等；图片、图表、演讲者备注不在文本提取范围 |
| XLSX | 读取工作表中存储的单元格与公式 | 工作表!单元格；保留公式和缓存值，不重算，日期可能是 Excel 序列值 |
| PDF | 当前 Python 的 pypdf | Page 1 等；无文字页提示 OCR，整份无文字则不写入 raw；表格顺序和版式要复核 |
| MD/TXT/HTML | UTF-8 文本/基础 HTML 文本提取 | 标题或引文；HTML 去脚本和样式，UTF-8 之外的编码需先确认 |
| DOC/PPT/XLS、图片、扫描件 | 复用原生应用/LibreOffice/OCR | 不伪称已接通；先转换到临时派生文件，明确转换链与定位限制 |

## 运行

在当前已批准项目内准备 vault 和外部原件目录；所有临时文件、转换产物和 LibreOffice 用户配置也留在项目内。

```bash
python ${SKILL_DIR}/scripts/import_document.py "<external-source.docx>" --wiki-root "<wiki_root>" --output "raw/documents/source.md"
```

PDF 同样使用这个入口，前提是这次调用的解释器确实能导入 pypdf。转换器不会安装依赖、读取浏览器资料或调用云模型。原生 Office 提取不需要额外 Python 包。

成功时输出 JSON 并在派生文本 frontmatter 保留：

- `original_ref`、`source_format`、`source_hash`：原件引用、格式、原件 SHA-256。
- `source_path`、`derived_text_hash`：raw 路径与派生正文 SHA-256。
- `extraction_method`、`converter_version`、`locator_scheme`：提取方法、转换器版本和定位能力。
- `warnings`：需要 OCR、图片或原生页面复核的缺口。

同样内容再次导入返回 unchanged；同名输出但内容变化时拒绝覆盖，使用新版本文件名。raw 不能被当作用户反馈区。阅读卡复制这些实际元数据，摘录使用正文中已有的 locator；不能为了满足模板虚构页码。

## LibreOffice 复用

已有 LibreOffice 可用于旧 Office 格式转换、导出 PDF 与版式复核。先验证实际入口；转换时使用 `--headless`、项目内独立 `-env:UserInstallation=file:///...` 和项目内 `--outdir`，通过进程 API 的参数数组传递路径并设超时。不要共享正在使用的日常配置，也不要结束用户已有 Office 进程。

原件保持不动，转换结果先放项目 drafts；核验格式、页数和关键内容后，再将派生文本交给导入器。阅读卡同时记录原始文件与中间派生文件的引用/哈希，来源页码按实际 PDF 或原件标明，不能混用。不要将转换生成的文件冒充原始 Office 文件。

## MarkItDown（可选）

优先复用已有 MarkItDown 环境。缺少原生支持且用户同意安装时，才按 [Microsoft 官方说明](https://github.com/microsoft/markitdown) 在批准的独立环境安装所需格式 extras；本 Skill 不捆绑该库。

```bash
python ${SKILL_DIR}/scripts/import_document.py "<external-file>" --wiki-root "<wiki_root>" --output "raw/documents/source.md" --engine markitdown
```

该模式关闭插件，不传云模型客户端。转换器若没有提供可验证的页码/slide/单元格定位，就写 `locator_scheme: none`；关键引文回到原件核对。没有安装时返回 not_installed，不静默安装。

## 完成后

检查原件哈希未变、raw 正文可读、阅读卡元数据一致；运行实际阅读卡校验。用一份允许使用的样本先走完“原件 → 派生文本 → 阅读卡”，再扩大到批量。大体量、密码保护、宏、损坏包或复杂嵌入内容单独处理；这里的提取器不保证版式保真或所有隐藏内容覆盖。

## 笔记属性中文化（3.7.1）

中文知识库的自定义笔记属性使用中文名称（如标题、日期、文本路径、原件位置、原件哈希、来源引用），仅保留系统属性 tags、aliases、cssclasses。脚本兼容旧英文键，中文新输出自动转换；未知英文自定义键会阻止写入，需先补充明确中文名称。内部分析 JSON、缓存和导入器返回字段仍使用稳定的英文标识，不直接当作笔记属性名。原文与用户批注不翻译。
