## 页面格式规范（强制）

**在生成任何 wiki 页面之前，AI 必须先读取 `<wiki_root>/.wiki-rules.md`。** 该文件是格式的权威来源。只有根目录规则不存在时，才兼容读取 `<wiki_root>/wiki/.wiki-rules.md`。以下为内置快速参考：

### YAML Frontmatter（每个页面必须有）

```yaml
---
标题: "页面标题"
日期: YYYY-MM-DD
tags:
  - type/<类型标签>
  - domain/<领域标签>
  - status/<状态标签>
aliases:
  - 别名1
置信度: <high|medium|low>
---
```

必填字段：`标题`、`日期`、`tags`（type/domain/status 各至少一个）、`置信度`。

### 三层中文标签体系

**type（页面性质）— 必选一个**：`type/实体`\|`type/工具`\|`type/概念`\|`type/综述`\|`type/索引`\|`type/日志`

**domain（知识领域）— 至少一个，可多选**：`domain/AI`\|`domain/命令行`\|`domain/开发`\|`domain/Obsidian`\|`domain/效率`\|`domain/法律`\|`domain/财务`\|`domain/通用`

**status（状态）— 必选一个**：`status/草稿`\|`status/已审核`\|`status/过时`\|`status/活跃`

新页面一律 `status/草稿`。index.md 和 log.md 使用 `status/活跃`。

### 领域扩展规则

内容不属于已有 domain 时：AI 提议新标签（2-4 字中文）→ 用户确认 → 写入 `.wiki-rules.md`。

### 段标题语言

页面段标题遵循 WIKI_LANG；以下为中文示例，English 使用对应英文标题：
```
## 概述
## 关键事实 / 声明
## 相关页面
## 反方观点 / 数据缺口
## 来源
```

内链一律 `[[wikilink]]` 格式。

### 双向链接规则（必须）

创建或更新页面后：
1. 扫描该页面中所有 `[[wikilink]]`
2. 读取每个被引用的已有页面，在其 `## 相关页面` 段追加反向链接

---

中文知识库的自定义属性名统一中文，tags、aliases、cssclasses 保留 Obsidian 原名。映射以 scripts/property-names.json 为准；旧英文键仅用于兼容读取。内部分析 JSON 和缓存标识不属于笔记属性。
