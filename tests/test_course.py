"""Synthetic fixtures only. Run with python3 -m unittest discover -s tests -v."""
import contextlib
import csv
import io
from pathlib import Path
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1] / ".agents" / "skills" / "xiaoya-course-builder"
sys.path.insert(0, str(ROOT / "scripts"))
import course
from audit_slides import inspect


class LedgerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name) / "草稿"
        course.init(self.work, "课堂示例", "1.5", "0", "45")
        self.row = ["U01", "比例与判断", "1.5", "0", "计算", "分数", "可比吗", "计算卡", "分母", "大纲一"]

    def update(self, name, edit):
        path = self.work / (name + ".csv")
        with path.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
        edit(rows)
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f).writerows(rows)

    def run_check(self, pilot=False):
        with contextlib.redirect_stdout(io.StringIO()):
            return course.check(self.work, pilot)

    def test_blank_pending(self):
        self.assertEqual(self.run_check(), 2)

    def test_no_overwrite(self):
        with self.assertRaises(FileExistsError):
            course.init(self.work, "同名")
        self.assertIn("课堂示例", (self.work / "course.json").read_text(encoding="utf-8"))

    def test_bad_numbers(self):
        for value in ["NaN", "-1", "Infinity", "一"]:
            with self.assertRaises(ValueError):
                course.amount(value)

    def test_too_many_hours(self):
        self.row[2] = "2"
        self.update("单元", lambda r: r.append(self.row))
        self.assertEqual(self.run_check(True), 1)

    def test_duplicate_units(self):
        self.row[2] = "0.5"
        self.update("单元", lambda r: r.extend([self.row, self.row]))
        self.assertEqual(self.run_check(), 1)

    def test_unmapped_item(self):
        self.update("题库索引", lambda r: r.append(["Q1", "U99"] + ["示例"] * 6))
        self.assertEqual(self.run_check(), 1)

    def test_preserve_checks(self):
        self.update("验收", lambda r: r.pop())
        self.assertEqual(self.run_check(), 1)

    def test_proof_required(self):
        self.update("验收", lambda r: r[1].__setitem__(-2, "通过"))
        self.assertEqual(self.run_check(), 1)

    def test_preview_is_not_submission(self):
        def wrong(rows):
            for row in rows:
                if row[0] == "C09":
                    row[-2:] = ["通过", "教师试答成功 0/0"]
        self.update("验收", wrong)
        self.assertEqual(self.run_check(), 1)

    def test_pilot_can_be_a_subset(self):
        self.row[2] = "1"
        self.update("单元", lambda r: r.append(self.row))

        def fill(rows):
            for row in rows[1:]:
                if row[0].startswith("S"):
                    row[-2:] = ["通过", "模拟证据 " + row[0]]
        self.update("验收", fill)
        self.assertEqual(self.run_check(True), 0)
        self.assertEqual(self.run_check(), 2)

    def test_full_ledger(self):
        self.update("单元", lambda r: r.append(self.row))
        self.update("题库索引", lambda r: r.append(["Q1", "U01"] + ["示例"] * 6))

        def fill(rows):
            for row in rows[1:]:
                row[-2:] = ["通过", "模拟证据 " + row[0]]
                if row[0].startswith("A"):
                    row[-4:-2] = ["虚构范围", "模拟结果"]
                if row[0] == "C09":
                    row[-1] = "学生实测，模拟任务提交后收到反馈，虚构记录 Z9"
        for name in ("验收", "助教"):
            self.update(name, fill)
        self.assertEqual(self.run_check(), 0)


class SlidesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.deck = self.dir / "投影.pptx"
        (self.dir / "互动 2.html").touch()

    def build(self, href="./互动%202.html", embedded=False, note="private-note"):
        with ZipFile(self.deck, "w") as z:
            z.writestr("ppt/presentation.xml",
                       '<p xmlns:r="urn:r"><sldIdLst><sldId r:id="a"/><sldId r:id="b"/></sldIdLst></p>')
            z.writestr("ppt/_rels/presentation.xml.rels",
                       '<r><i Id="a" Target="/ppt/slides/slide9.xml"/>'
                       '<i Id="b" Target="slides/slide1.xml"/></r>')
            z.writestr("ppt/slides/slide9.xml", '<s xmlns:r="urn:r"><hlinkClick r:id="x"/>'
                       '<blip r:embed="g"/></s>')
            z.writestr("ppt/slides/slide1.xml", '<s show="0"/>')
            z.writestr("ppt/slides/_rels/slide9.xml.rels",
                       '<r><i Id="n" Type="r/notesSlide" Target="../notesSlides/notesSlide3.xml"/>'
                       '<i Id="g" Type="r/image" Target="../media/sample.gif"/>'
                       f'<i Id="x" Type="r/hyperlink" TargetMode="External" Target="{href}"/></r>')
            z.writestr("ppt/media/sample.gif", b"GIF89a")
            z.writestr("ppt/notesSlides/notesSlide3.xml", f'<n><sp><t>{note}</t></sp></n>')
            z.writestr("ppt/slides/_rels/slide1.xml.rels",
                       '<r><i Id="n" Type="r/notesSlide" Target="../notesSlides/notesSlide2.xml"/></r>')
            z.writestr("ppt/notesSlides/notesSlide2.xml", '<n><sp><ph type="sldNum"/><t>2</t></sp></n>')
            if embedded:
                z.writestr("ppt/embeddings/data.xlsx", b"mock")

    def test_display_order_and_placeholder(self):
        self.build()
        report = inspect(self.deck, "teacher")
        self.assertEqual(report["页序"], ["slide9.xml", "slide1.xml"])
        self.assertEqual(report["隐藏页"], [2])
        self.assertEqual(report["含备注页"], [1])
        self.assertEqual(report["GIF引用页"], [1])
        self.assertEqual(report["外部关系"][0]["状态"], "本地文件存在")
        self.assertNotIn("private-note", str(report))

    def test_student_notes_and_attachment(self):
        self.build(embedded=True)
        result = inspect(self.deck, "screen")
        self.assertIn("投屏版存在备注正文", result["错误"])
        self.assertTrue(any("嵌入" in x for x in result["待核"]))

    def test_backup_is_not_hidden_and_notes_can_drift(self):
        self.build(note="Notes第 9 页 备用页 第 2 页不放映")
        report = inspect(self.deck, "teacher")
        self.assertEqual(report["备注标为备用页"], [1])
        self.assertEqual(report["隐藏页"], [2])
        self.assertEqual(report["含跳页提示"], [1])
        self.assertTrue(any("标为第 9 页" in x for x in report["待核"]))

    def test_missing_target(self):
        self.build("missing.html")
        self.assertIn("第 1 页缺少外部目标", inspect(self.deck, "teacher")["错误"])

    def test_outside_scope(self):
        self.build("../elsewhere.html")
        self.assertEqual(inspect(self.deck, "teacher")["外部关系"][0]["状态"], "超出课件包")


if __name__ == "__main__":
    unittest.main()
