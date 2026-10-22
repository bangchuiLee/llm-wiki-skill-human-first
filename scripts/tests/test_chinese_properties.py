import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SCRIPTS))
from note_properties import localize_document,unknown_english_properties,normalize_frontmatter
from initialize import initialize
from import_document import import_document
from wiki_store import write_card,cache_check


class ChinesePropertyTests(unittest.TestCase):
    def test_rename_preserves_values_body_and_system_fields(self):
        text='---\nsource_path: raw/a.md\ntitle: Example\ntags: [type/概念]\naliases: [Alias]\ncssclasses: [wide]\n---\n\n# English original\nsource_path: this is original text\n'
        changed=localize_document(text)
        self.assertIn('文本路径: raw/a.md',changed)
        self.assertIn('tags: [type/概念]',changed)
        self.assertIn('aliases: [Alias]',changed)
        self.assertIn('cssclasses: [wide]',changed)
        self.assertEqual(changed.split('\n---\n',1)[1],text.split('\n---\n',1)[1])
        self.assertEqual(unknown_english_properties(changed),[])
        self.assertEqual(localize_document(changed),changed)
        self.assertEqual(normalize_frontmatter('文本路径: raw/a.md\n置信度: low'),'source_path: raw/a.md\nconfidence: low')

    def test_bilingual_conflict_is_not_silently_overwritten(self):
        with self.assertRaisesRegex(ValueError,'Conflicting'):
            localize_document('---\nsource_path: a.md\n文本路径: b.md\n---\n')

    def test_new_import_writer_validator_and_source_signal(self):
        with tempfile.TemporaryDirectory() as temporary:
            area=Path(temporary)
            root=initialize(area/'vault','中文属性测试')
            original=area/'source.md';original.write_text('# User original\n\nEnglish source stays unchanged.',encoding='utf-8')
            metadata=import_document(original,root,'raw/notes/test.md')
            raw=(root/metadata['source_path']).read_text(encoding='utf-8')
            self.assertEqual(unknown_english_properties(raw),[])
            self.assertIn('## 输入正文',raw)
            self.assertIn('English source stays unchanged.',raw)
            content=area/'card.md'
            values={'title':'测试卡','source_type':'file',**metadata,'sources':[metadata['source_path']]}
            content.write_text('---\n'+'\n'.join(k+': '+json.dumps(v,ensure_ascii=False) for k,v in values.items())+'\n---\n\n# 测试卡\n\n## 原文定位\n\n## 我的批注与学习反馈\n',encoding='utf-8')
            write_card(root/metadata['source_path'],'wiki/sources/test.md',content)
            card=(root/'wiki/sources/test.md').read_text(encoding='utf-8')
            self.assertEqual(unknown_english_properties(card),[])
            self.assertEqual(cache_check(root/metadata['source_path']),'HIT')
            spec=importlib.util.spec_from_file_location('validator',SCRIPTS/'validate-reading-contract.py')
            validator=importlib.util.module_from_spec(spec);spec.loader.exec_module(validator)
            self.assertEqual(validator.validate_contract(root),[])
            for template in (root/'templates').glob('*.md'):
                self.assertEqual(unknown_english_properties(template.read_text(encoding='utf-8')),[])
            output=subprocess.run(['node',str(SCRIPTS/'source-signal-coverage.js'),str(root)],capture_output=True,text=True,encoding='utf-8',timeout=30)
            self.assertEqual(output.returncode,0,output.stderr)
            self.assertEqual(json.loads(output.stdout)['summary']['ok'],1)
            content.write_text(card.replace('标题:', 'unmapped_custom_property:'),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'Chinese name'):
                write_card(root/metadata['source_path'],'wiki/sources/test.md',content)
            self.assertEqual((root/'wiki/sources/test.md').read_text(encoding='utf-8'),card)

    def test_english_vault_remains_supported(self):
        with tempfile.TemporaryDirectory() as temporary:
            area=Path(temporary);root=initialize(area/'vault','English','English')
            original=area/'source.txt';original.write_text('Source text',encoding='utf-8')
            result=import_document(original,root,'raw/notes/test.md')
            raw=(root/result['source_path']).read_text(encoding='utf-8')
            self.assertIn('source_path:',raw)
            self.assertIn('## Input text',raw)


if __name__=='__main__':unittest.main()
