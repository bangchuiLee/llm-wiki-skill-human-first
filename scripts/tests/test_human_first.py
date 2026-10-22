"""Regression checks using synthetic files only; no personal vault access."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import wiki_store as store
import import_document as importer
from initialize import initialize


class HumanFirstTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.area = Path(self.tmp.name)
        self.root = self.area / "vault"
        self.root.mkdir()
        (self.root / ".wiki-schema.md").write_text("schema", encoding="utf-8")
        (self.root / ".wiki-rules.md").write_text("rules", encoding="utf-8")
        self.raw = self.root / "raw" / "notes" / "input.md"
        self.raw.parent.mkdir(parents=True)
        self.raw.write_text("source evidence", encoding="utf-8")
        self.content = self.area / "candidate.md"
        self.target = self.root / "wiki" / "sources" / "input.md"
        self.target.parent.mkdir(parents=True)
        self.content.write_text("# New\n\n## 我的批注与学习反馈\n\nold AI placeholder\n\n## 来源\nsource\n",encoding="utf-8")

    def write(self):
        return store.write_card(self.raw,"wiki/sources/input.md",self.content)

    def test_cache_failure_restores_original_card(self):
        self.target.write_bytes(b"prior card")
        with patch.object(store,"update_cache",side_effect=OSError("simulated disk failure")):
            with self.assertRaises(OSError): self.write()
        self.assertEqual(self.target.read_bytes(),b"prior card")
        self.assertEqual(next((self.root/".wiki-history").glob("*/previous.md")).read_bytes(),b"prior card")

    def test_cache_failure_removes_only_new_card(self):
        with patch.object(store,"update_cache",side_effect=OSError("simulated disk failure")):
            with self.assertRaises(OSError): self.write()
        self.assertFalse(self.target.exists())
        self.assertTrue(self.raw.exists())

    def test_recompile_preserves_personal_feedback(self):
        self.target.write_text("# Old\n\n## 我的批注与学习反馈\n\n我的反驳，不能丢失。\n\n## 来源\nold\n",encoding="utf-8")
        self.write()
        value=self.target.read_text(encoding="utf-8")
        self.assertIn("我的反驳，不能丢失。",value)
        self.assertNotIn("old AI placeholder",value)

    def test_english_feedback_is_also_preserved(self):
        self.target.write_text("# Old\n\n## My notes and learning feedback\n\nMy own objection.\n\n## Sources\nold\n",encoding="utf-8")
        self.write()
        self.assertIn("My own objection.",self.target.read_text(encoding="utf-8"))

    def test_feedback_mode_does_not_modify_source_facts(self):
        self.write()
        self.content.write_text(self.target.read_text(encoding="utf-8").replace("# New","# Changed source fact"),encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"another section"):
            store.write_card(self.raw,"wiki/sources/input.md",self.content,feedback_only=True)

    def test_feedback_mode_updates_only_personal_block(self):
        self.write()
        self.content.write_text(self.target.read_text(encoding="utf-8").replace("old AI placeholder","My own interpretation"),encoding="utf-8")
        store.write_card(self.raw,"wiki/sources/input.md",self.content,feedback_only=True)
        self.assertIn("My own interpretation",self.target.read_text(encoding="utf-8"))

    def test_context_and_input_changes_invalidate_cache(self):
        self.write()
        self.assertEqual(store.cache_check(self.raw),"HIT")
        (self.root/"purpose.md").write_text("new research purpose",encoding="utf-8")
        self.assertEqual(store.cache_check(self.raw),"MISS:context_changed")
        self.raw.write_text("new source",encoding="utf-8")
        self.assertEqual(store.cache_check(self.raw),"MISS:hash_changed")

    def test_output_cannot_escape_reading_cards(self):
        with self.assertRaises(ValueError):
            store.write_card(self.raw,"../../escape.md",self.content)

    def test_existing_write_lock_blocks_without_overwrite(self):
        (self.root/".wiki-tmp").mkdir()
        (self.root/".wiki-tmp/write.lock").write_text("busy")
        with self.assertRaises(FileExistsError): self.write()
        self.assertFalse(self.target.exists())

    def test_archive_preview_and_restorable_copy(self):
        preview=store.archive_file(self.root,"raw/notes/input.md",False)
        self.assertFalse(preview["applied"])
        self.assertTrue(self.raw.exists())
        result=store.archive_file(self.root,"raw/notes/input.md",True)
        self.assertFalse(self.raw.exists())
        self.assertEqual((self.root/result["archive"]).read_text(),"source evidence")

    def test_recovery_rejects_external_edits(self):
        self.write()
        operation=next((self.root/".wiki-history").glob("*/operation.json"))
        data=json.loads(operation.read_text()); data["state"]="prepared"
        operation.write_text(json.dumps(data))
        self.target.write_text("external edit")
        with self.assertRaisesRegex(ValueError,"External edit"):
            store.recover(self.root,operation)
        self.assertEqual(self.target.read_text(),"external edit")

    def test_recovery_restores_interrupted_update(self):
        self.target.write_text("old")
        self.write()
        operation=next((self.root/".wiki-history").glob("*/operation.json"))
        data=json.loads(operation.read_text()); data["state"]="prepared"
        operation.write_text(json.dumps(data))
        store.recover(self.root,operation)
        self.assertEqual(self.target.read_text(),"old")
        self.assertEqual(store.cache_check(self.raw),"MISS:no_entry")

    def office(self,name,files):
        source=self.area/name
        with ZipFile(source,"w") as archive:
            for key,value in files.items(): archive.writestr(key,value)
        return source

    def test_docx_locators_and_original_immutability(self):
        source=self.office("sample.docx",{"word/document.xml":'<w:document xmlns:w="'+importer.NS['w']+'"><w:body><w:p><w:r><w:t>My readable evidence</w:t></w:r></w:p></w:body></w:document>'})
        original=source.read_bytes()
        metadata=importer.import_document(source,self.root,"raw/documents/sample.md")
        self.assertEqual(source.read_bytes(),original)
        self.assertEqual(metadata["source_hash"],store.digest(original))
        self.assertIn("Word body block 1",(self.root/metadata["source_path"]).read_text(encoding="utf-8"))
        self.assertEqual(importer.import_document(source,self.root,"raw/documents/sample.md")["state"],"unchanged")
        with self.assertRaises(ValueError): importer.import_document(source,self.root,"../escape.md")

    def test_pptx_uses_presentation_order_not_filename(self):
        source=self.office("slides.pptx",{
            "ppt/presentation.xml":'<p:presentation xmlns:p="'+importer.NS['p']+'" xmlns:r="'+importer.NS['r']+'"><p:sldIdLst><p:sldId r:id="b"/><p:sldId r:id="a"/></p:sldIdLst></p:presentation>',
            "ppt/_rels/presentation.xml.rels":'<Relationships><Relationship Id="a" Target="slides/slide1.xml"/><Relationship Id="b" Target="slides/slide2.xml"/></Relationships>',
            "ppt/slides/slide1.xml":'<a:p xmlns:a="'+importer.NS['a']+'"><a:r><a:t>Second</a:t></a:r></a:p>',
            "ppt/slides/slide2.xml":'<a:p xmlns:a="'+importer.NS['a']+'"><a:r><a:t>First</a:t></a:r></a:p>'})
        chunks,locator,_,_=importer.extract(source)
        self.assertEqual(locator,"slide")
        self.assertIn("First",chunks[0][1])

    def test_xlsx_cell_and_formula_locators(self):
        source=self.office("sheet.xlsx",{
            "xl/workbook.xml":'<workbook xmlns="'+importer.NS['s']+'" xmlns:r="'+importer.NS['r']+'"><sheets><sheet name="Plan" r:id="a"/></sheets></workbook>',
            "xl/_rels/workbook.xml.rels":'<Relationships><Relationship Id="a" Target="worksheets/sheet1.xml"/></Relationships>',
            "xl/worksheets/sheet1.xml":'<worksheet xmlns="'+importer.NS['s']+'"><sheetData><row><c r="B2"><f>1+2</f><v>3</v></c></row></sheetData></worksheet>'})
        chunks,locator,_,_=importer.extract(source)
        self.assertEqual(locator,"sheet_range")
        self.assertIn("Plan!B2: formula=1+2; cached=3",chunks[0][1])

    def test_empty_text_import_does_not_create_raw_placeholder(self):
        source=self.area/'empty.txt';source.write_text('',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'empty_result'):
            importer.import_document(source,self.root,'raw/notes/empty.md')
        self.assertFalse((self.root/'raw/notes/empty.md').exists())

    def test_import_rejects_conflicts_and_in_vault_original(self):
        source=self.area/"note.txt"; source.write_text("first",encoding="utf-8")
        importer.import_document(source,self.root,"raw/notes/new.md")
        source.write_text("changed",encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"conflict"):
            importer.import_document(source,self.root,"raw/notes/new.md")
        with self.assertRaisesRegex(ValueError,"outside"):
            importer.import_document(self.raw,self.root,"raw/notes/copy.md")

    def test_pdf_page_locators_and_scan_fallback(self):
        from reportlab.pdfgen import canvas
        from pypdf import PdfWriter
        source=self.area/"sample.pdf"
        page=canvas.Canvas(str(source)); page.drawString(72,700,"Page evidence"); page.showPage(); page.save()
        chunks,locator,_,_=importer.extract(source)
        self.assertEqual(locator,"page")
        self.assertEqual(chunks[0][0],"Page 1")
        self.assertIn("Page evidence",chunks[0][1])
        writer=PdfWriter(); writer.add_blank_page(width=100,height=100)
        blank=self.area/"scan.pdf"
        with blank.open("wb") as stream: writer.write(stream)
        with self.assertRaisesRegex(ValueError,"OCR required"): importer.extract(blank)

    def test_initialize_never_overwrites_and_has_one_rule(self):
        with self.assertRaises(ValueError): initialize(self.root,"Topic")
        newroot=self.area/"new-vault"
        initialize(newroot,"测试", "English")
        self.assertTrue((newroot/".wiki-rules.md").is_file())
        self.assertFalse((newroot/"wiki/.wiki-rules.md").exists())
        self.assertTrue((newroot/"templates/source-card.md").is_file())
        self.assertIn("## Original location",(newroot/"templates/source-card.md").read_text(encoding="utf-8"))

    def test_actual_card_validator_detects_import_tampering(self):
        spec=importlib.util.spec_from_file_location("validator",SCRIPTS/"validate-reading-contract.py")
        validator=importlib.util.module_from_spec(spec); spec.loader.exec_module(validator)
        source=self.area/"note.txt"; source.write_text("original",encoding="utf-8")
        metadata=importer.import_document(source,self.root,"raw/notes/new.md")
        fields={"source_type":"local_document",**metadata}
        card="---\n"+"\n".join(key+": "+json.dumps(value,ensure_ascii=False) for key,value in fields.items())+"\n---\n\n## 原文定位\n\n## 我的批注与学习反馈\n"
        self.target.write_text(card,encoding="utf-8")
        self.assertEqual(validator.validate_cards(self.root),[])
        raw=self.root/metadata["source_path"]
        raw.write_text(raw.read_text(encoding="utf-8").replace("## Input text","## Changed text"),encoding="utf-8")
        self.assertTrue(any("hash mismatch" in item for item in validator.validate_cards(self.root)))

    def test_upstream_parser_and_local_resolution_do_not_guess(self):
        for directory in ("entities","topics"): (self.root/"wiki"/directory).mkdir()
        (self.root/"wiki/entities/Same.md").write_text("# Same")
        (self.root/"wiki/topics/Same.md").write_text("# Same")
        self.target.write_text('[[Same]]\n[[wiki/entities/Same#Heading|Display]]\n`[[CodeMissing]]`\n```\n[[FenceMissing]]\n```\n[待创建: [[Future]]]\n[[TrulyMissing]]\n',encoding="utf-8")
        result=subprocess.run(["node",str(SCRIPTS/"check-links.js"),str(self.root),"--strict","--json"],capture_output=True,text=True,encoding="utf-8",timeout=30)
        self.assertEqual(result.returncode,2,result.stderr)
        report=json.loads(result.stdout)
        codes=[item["code"] for item in report["groups"]]
        self.assertIn("ambiguous",codes); self.assertIn("pending",codes); self.assertIn("missing",codes)
        self.assertFalse(any("CodeMissing" in item.get("target","") or "FenceMissing" in item.get("target","") for item in report["groups"]))
        self.assertTrue(any(edge['to']=='wiki/entities/Same.md' for edge in report['edges']))

    def test_link_checker_keeps_image_asset_checks(self):
        self.target.write_text('---\nimage_paths:\n  - raw/assets/missing.png\nsources: []\n---\n# Card\n',encoding="utf-8")
        result=subprocess.run(["node",str(SCRIPTS/"check-links.js"),str(self.root),"--strict","--json"],capture_output=True,text=True,encoding="utf-8",timeout=30)
        self.assertEqual(result.returncode,2,result.stderr+result.stdout)
        self.assertTrue(any(item['code']=='missing_image' for item in json.loads(result.stdout)['groups']))


if __name__=="__main__": unittest.main()
