import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from read_passage import passage
from wiki_store import digest, file_digest


class PassageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "a.md"
        self.path.write_bytes("甲\r\n乙丙".encode())

    def test_window_and_no_outputs(self):
        self.assertTrue(passage(self.path, limit=1)["more_in_unit"])
        result = passage(self.path, start=3, limit=2, fingerprint=True)
        self.assertEqual(result["excerpt"], "乙丙")
        self.assertFalse(result["more_in_unit"])
        self.assertEqual(result["source_hash"], digest(self.path.read_bytes()))
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_boundaries(self):
        for args in [(0, 0, 2), (1, -1, 2), (1, 0, 6001), (1, 999, 2)]:
            with self.assertRaises(ValueError):
                passage(self.path, *args)

    def test_digest_compatibility(self):
        content = b"abc" * 500000
        self.path.write_bytes(content)
        self.assertEqual(file_digest(self.path), digest(content))

    def test_epub_spine(self):
        path = self.path.with_suffix(".epub")
        with ZipFile(path, "w") as z:
            z.writestr("META-INF/container.xml", '<container><rootfile full-path="O/a.opf"/></container>')
            z.writestr("O/a.opf", '<package><manifest><item id="b" href="p%202.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="b"/></spine></package>')
            z.writestr("O/p 2.xhtml", "<p>正文</p><script>hidden</script>")
        self.assertEqual(passage(path)["excerpt"].strip(), "正文")
        with self.assertRaises(ValueError):
            passage(path, 2)
