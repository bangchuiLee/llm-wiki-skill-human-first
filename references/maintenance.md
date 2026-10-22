# 可恢复维护

## 移除素材

先定位 raw、阅读卡及引用页，使用 check-links.js 报告和 delete-helper.sh scan-refs 作为线索，逐页读取确认影响。默认只预览；用户明确授权移除后，对每个确定文件执行：

```bash
python ${SKILL_DIR}/scripts/wiki_store.py archive <wiki_root> raw/notes/example.md
python ${SKILL_DIR}/scripts/wiki_store.py archive <wiki_root> raw/notes/example.md --apply
```

每次只接受一个 raw/wiki Markdown 文件；先复制并校验到 .wiki-trash/，再移除原路径。回执保留原相对路径和哈希。恢复前核验回执和哈希，原路径占用时停止，不覆盖。引用清理保留其他来源和个人反馈；不自动删除实体/主题页。更新 index/log，失效缓存，并检查断链。备份不自动过期删除。外部二进制原件始终保留。

## 中断与恢复

create-source-page.sh 在 .wiki-history/<operation>/ 中保留 previous.md 与 operation.json。正常缓存失败会恢复旧卡。进程被强制结束可能留下 write.lock：先确认没有写入进程在运行、检查操作记录并备份当前候选，才移除该锁；不能因锁存在自动杀进程或清理。

```bash
python ${SKILL_DIR}/scripts/wiki_store.py recover <wiki_root> <wiki_root>/.wiki-history/<operation>/operation.json
```

只有 prepared 操作可恢复；当前内容与记录不符时拒绝覆盖，保留全部版本人工处理。恢复后失效该卡缓存，重新检验。不要把此恢复记录写入公开仓库。

## 对话结晶

仅处理用户主动提供或明确指定的对话，生成 wiki/synthesis/sessions/<主题>-<日期>.md。来源为对话，标注 INFERRED；记录洞见、决策及依据，更新 index.md 与 log.md。不要伪造一手来源，不自动扩散到实体页。
