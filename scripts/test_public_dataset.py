"""Synthetic public-path regression; no private papers, models or production writes."""
import json,subprocess,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class PublicDatasetTests(unittest.TestCase):
 def test_pdf_review_export_query_and_source_gates(self):
  with tempfile.TemporaryDirectory() as folder:
   out=Path(folder)/"run"
   p=subprocess.run([sys.executable,"-X","utf8","-B",str(ROOT/"examples/synthetic-materials/demo.py"),"--output",str(out),"--approve-synthetic"],capture_output=True,text=True,encoding="utf-8")
   self.assertEqual(0,p.returncode,p.stdout+p.stderr)
   receipt=json.loads((out/"receipt.json").read_text())
   self.assertEqual(0,receipt["pending_export_records"]);self.assertEqual(1,receipt["approved_export_records"])
   self.assertEqual("already_committed",receipt["duplicate_status"]);self.assertTrue(receipt["source_change_blocked"])
 def test_manual_default_never_approves(self):
  with tempfile.TemporaryDirectory() as folder:
   out=Path(folder)/"run"
   p=subprocess.run([sys.executable,"-X","utf8","-B",str(ROOT/"examples/synthetic-materials/demo.py"),"--output",str(out)],capture_output=True,text=True,encoding="utf-8")
   self.assertEqual(0,p.returncode,p.stdout+p.stderr)
   self.assertEqual([],json.loads((out/"pending-export/records.json").read_text()))
   self.assertFalse((out/"approved").exists())
if __name__=="__main__":unittest.main()
