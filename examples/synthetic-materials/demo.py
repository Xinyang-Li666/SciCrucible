"""Synthetic acceptance only. --approve-synthetic simulates, never claims human review."""
import argparse,json,subprocess,sys,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"scripts"))
from material_data.store import load,write,catalog_hash

def cli(*args,ok=True):
 p=subprocess.run([sys.executable,"-X","utf8","-B",str(ROOT/"scripts/material_dataset.py"),*map(str,args)],capture_output=True,text=True,encoding="utf-8")
 if ok and p.returncode:raise RuntimeError(p.stdout+p.stderr)
 return json.loads(p.stdout if not p.returncode else p.stderr)
def run(out,approve):
 import fitz
 out=Path(out).resolve();out.mkdir(parents=True,exist_ok=False);source=out/"input";source.mkdir()
 doc=fitz.open();page=doc.new_page();page.insert_text((72,72),"SYNTHETIC EXAMPLE - NOT RESEARCH DATA.\nSample SYN-A had rate 3.6 um/s at 300 K.");doc.save(source/"synthetic.pdf");doc.close()
 from public_pdf_extract import extract
 extract(source/"synthetic.pdf",HERE/"rule.json",out/"extract")
 cli("prepare","--input",out/"extract/raw.json","--mapping",HERE/"mapping.json","--profile",HERE/"profile.json","--evidence",out/"extract/evidence.json","--source-root",out/"extract/source","--output-dir",out/"prepared")
 request=load(out/"prepared/review-request.json")
 write(out/"human-response-template.json",{"request_id":request["request_id"],"payload_sha256":request["payload_sha256"],"answers":[{**q,"decision":"insufficient","reason":"Human must inspect quoted PDF evidence"} for q in request["questions"]]})
 pending=cli("stage","--prepared",out/"prepared","--output-dir",out/"pending")
 assert pending["accepted"]==0
 cli("init","--dataset",out/"dataset","--dataset-id","synthetic-rate","--profile-version","1")
 cli("commit","--dataset",out/"dataset","--batch",out/"pending","--expected-catalog-sha256",catalog_hash(out/"dataset"))
 cli("export","--dataset",out/"dataset","--output-dir",out/"pending-export")
 assert load(out/"pending-export/records.json")==[]
 if not approve:return {"status":"awaiting_human_review","output":str(out)}
 response=load(out/"human-response-template.json")
 for answer in response["answers"]:answer.update(decision="supported",reason="Synthetic acceptance simulation only; not actual human review")
 write(out/"synthetic-responses.json",[{"request":request,"response":response}])
 accepted=cli("stage","--prepared",out/"prepared","--reviews",out/"synthetic-responses.json","--output-dir",out/"approved")
 assert accepted["accepted"]==1
 cli("commit","--dataset",out/"dataset","--batch",out/"approved","--expected-catalog-sha256",catalog_hash(out/"dataset"))
 duplicate=cli("commit","--dataset",out/"dataset","--batch",out/"approved","--expected-catalog-sha256",catalog_hash(out/"dataset"));assert duplicate["status"]=="already_committed"
 cli("export","--dataset",out/"dataset","--output-dir",out/"export")
 rows=load(out/"export/records.json");assert len(rows)==1
 query=cli("query","--dataset",out/"dataset","--record-id",rows[0]["record_id"],"--limit","1","--max-chars","10000");assert query["returned_records"]==1
 write(out/"query.json",query)
 receipt={"status":"synthetic_acceptance_passed","record_id":rows[0]["record_id"],"dataset":str(out/"dataset"),"pending_export_records":0,"approved_export_records":1,"duplicate_status":duplicate["status"],"human_review":"simulated_explicitly","pdf":str(out/"extract/source/paper.pdf"),"physical_page":1}
 text_source=out/"extract/source/paper.txt";original=text_source.read_bytes();text_source.write_bytes(original+b"tampered")
 try:
  cli("commit","--dataset",out/"dataset","--batch",out/"approved","--expected-catalog-sha256",catalog_hash(out/"dataset"))
 except RuntimeError:receipt["source_change_blocked"]=True
 else:raise AssertionError("Changed source was not rejected")
 finally:text_source.write_bytes(original)
 write(out/"receipt.json",receipt);return receipt
if __name__=="__main__":
 ap=argparse.ArgumentParser();ap.add_argument("--output",required=True);ap.add_argument("--approve-synthetic",action="store_true");a=ap.parse_args();print(json.dumps(run(a.output,a.approve_synthetic)))
