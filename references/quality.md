## 工作流 5：lint（健康检查）

### 触发时机

- 用户主动说"检查知识库"
- 每次 ingest 后，如果素材总数是 10 的倍数，主动建议运行 lint

### 前置检查

执行**通用前置检查**（见 [共同约定](../SKILL.md#共同约定)）。如果没有可用知识库，提示用户先初始化。

1. **确定检查范围**：
   - 最近更新的 10 个页面（按文件修改时间排序）
   - 随机抽查的 10 个页面（避免遗漏旧页面的问题）
   - 如果页面总数 <= 20，检查全部

2. **Step 0：调用脚本做机械检查**（必须先做，不要跳过）：

   ```bash
   bash ${SKILL_DIR}/scripts/lint-runner.sh <wiki_root>
   ```

   脚本只读检查同名歧义、断链、待创建、跨平台路径冲突、孤立页和未索引页面；忽略代码示例。图片和来源信号缺口与实际阅读卡检查一并复核，不因链接存在就认定来源有效。

   退出码：`0` = 运行完成，`1` = 脚本自身错误（路径不存在、index.md 缺失）。
   如果 exit 1，向用户报告错误，不要继续。
   如果 exit 0，把脚本 stdout 读进上下文，作为后续 AI 判断类检查的基础素材。

3. **逐项检查**（AI 判断类，脚本做不了）：

   **矛盾信息**（阅读相关页面，检查是否有互相矛盾的说法）：
   - 列出发现的矛盾
   - 标注每处矛盾的来源页面

   **交叉引用缺失**（检查相关主题的页面之间是否应该互相链接但没链）：
   - 建议添加的交叉引用

   **置信度报告**（统计 `EXTRACTED` / `INFERRED` / `AMBIGUOUS` / `UNVERIFIED`）：
   - 高亮 `AMBIGUOUS` 条目，提醒用户优先验证
   - 抽查标注为 EXTRACTED 的条目，检查是否能在原始素材里找到对应原文
   - 如果发现 EXTRACTED 无法回溯到原文，提示用户回退为更低置信度或重新整理

   **补充建议**：基于 Step 0 脚本的孤立页/断链输出，给出修复建议（脚本只列问题，不给方案）
   - 孤立页面 → 建议从哪些相关页面添加 `[[链接]]`
   - 断链 → 建议为哪些概念创建新页面，或改写引用为已有页面

4. **输出报告**（按 `WIKI_LANG` 切换语言，整合 Step 0 脚本输出 + Step 3 AI 判断结果）：

   **zh**：
   ```
   知识库健康检查报告

   检查范围：最近更新 10 页 + 随机抽查 10 页（共 {N} 页）

   孤立页面（没有其他页面链接到它）：
   - [[某页面]] → 建议从 [[相关页面]] 添加链接

   断链（被链接但不存在）：
   - [[某概念]] → 建议创建新页面

   矛盾信息：
   - 关于"XX"，[[页面A]] 说是 Y，但 [[页面B]] 说是 Z

   缺失索引：
   - {文件名} 存在但未记录在 index.md 中

   置信度报告：
   - EXTRACTED：{N}
   - INFERRED：{N}
   - AMBIGUOUS：{N}
   - UNVERIFIED：{N}
   ```
   （英文版按「输出语言规则」生成，结构相同。）

5. **询问用户**：要自动修复哪些问题？（按 `WIKI_LANG` 用对应语言提问）

---

## 工作流 6：status（查看状态）

### 前置检查

执行**通用前置检查**（见 [共同约定](../SKILL.md#共同约定)）。如果没有可用知识库，提示用户先初始化。

### 步骤

1. 先运行 `bash ${SKILL_DIR}/scripts/source-registry.sh list` 读取来源总表
2. 获取知识库路径（按上面的 CWD 检查逻辑）
3. 统计：
   - 按来源总表中的 `source_label` 和 `raw_dir` 逐项统计 `raw/` 文件数
   - `wiki/entities/` 下的页面数
   - `wiki/topics/` 下的页面数
   - `wiki/sources/` 下的页面数
   - `wiki/comparisons/` 和 `wiki/synthesis/` 下的页面数
   - `purpose.md 是否存在`
4. 读取 `log.md` 最后 5 条记录
5. 读取 `index.md` 获取主题概览
6. 运行 `bash ${SKILL_DIR}/scripts/adapter-state.sh summary-human` 获取外挂状态
7. 运行 `node ${SKILL_DIR}/scripts/source-signal-coverage.js <wiki_root>` 获取来源信号覆盖数据，从返回 JSON 的 `summary` 中读取：
   - `ok`（已参与）、`missing_sources`（缺少 sources）、`empty_sources`（sources 为空）、`invalid_sources`（格式无效）、`not_applicable`（当前不参与）
8. **输出报告**（按 `WIKI_LANG` 切换语言）：

   **zh**：
   ```
   知识库状态：{主题}

   素材分布（按来源总表）：
   - {source_label}：{N}
   - {source_label}：{N}
   ...

   Wiki 页面：{总数} 页
     - 实体页：{N}
     - 主题页：{N}
     - 素材摘要：{N}
     - 对比分析：{N}
     - 综合分析：{N}

   图谱来源信号覆盖：
   - 已参与：{ok}
   - 缺少 sources：{missing_sources}
   - sources 为空：{empty_sources}
   - 格式无效：{invalid_sources}
   - 当前不参与：{not_applicable}

   研究方向：
   - purpose.md 是否存在：{是/否}

   最近活动：
   - {日期} ingest | {素材标题}
   - {日期} ingest | {素材标题}
   ...

   外挂状态：
   {summary-human 原文}

   建议：
   - 你可能想深入了解 {某主题}，已有 {N} 篇相关素材
   - {某实体} 被 {N} 篇素材提到，值得整理成独立页面
   ```
   （英文版按「输出语言规则」生成，结构相同。）

   外挂状态直接使用 `bash ${SKILL_DIR}/scripts/adapter-state.sh summary-human` 的输出，不要自己再重写一套来源清单。

---


## 路径与真实阅读卡检查（3.7）

先运行 `node ${SKILL_DIR}/scripts/check-links.js <wiki_root> --json`（lint-runner.sh 使用相同入口）。这是只读检查：同名裸链接列出全部候选，不猜目标；忽略代码示例，区别待创建与真正断链。加 --strict 时，数据错误退出 2，运行失败退出 1。来源信号统计另运行 source-signal-coverage.js；图片引用对照 raw/assets 实际文件检查。

再运行 `python ${SKILL_DIR}/scripts/validate-reading-contract.py <wiki_root>`；检查实际阅读卡字段、raw 路径、正文哈希及原件可回溯性。历史卡片问题只报告，不自动重写。图谱仍使用现有引擎，同名冲突应先解决；本次没有迁移上游图谱格式。

## 笔记属性中文化（3.7.1）

中文知识库的自定义笔记属性使用中文名称（如标题、日期、文本路径、原件位置、原件哈希、来源引用），仅保留系统属性 tags、aliases、cssclasses。脚本兼容旧英文键，中文新输出自动转换；未知英文自定义键会阻止写入，需先补充明确中文名称。内部分析 JSON、缓存和导入器返回字段仍使用稳定的英文标识，不直接当作笔记属性名。原文与用户批注不翻译。
