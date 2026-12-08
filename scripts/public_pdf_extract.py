"""Configurable literal regex extraction; candidates never imply semantic approval."""
import argparse,hashlib,json,re,shutil
from pathlib import Path
from material_data.store import write
from research_review.safety import validate_output_target

def extract(pdf,rule,out):
 import fitz
 pdf=Path(pdf).resolve();out=validate_output_target(out,Path(__file__).resolve().parents[1],[pdf])
 cfg=json.loads(Path(rule).read_text(encoding="utf-8"));out.mkdir(parents=True);source=out/"source";source.mkdir()
 shutil.copy2(pdf,source/"paper.pdf")
 with fitz.open(pdf) as doc: pages=[p.get_text() for p in doc]
 text="".join(pages);(source/"paper.txt").write_bytes(text.encode("utf-8"))
 rows=[];evidence=[];offset=0
 for page_no,page in enumerate(pages,1):
  for match in re.finditer(cfg["pattern"],page):
   data=match.groupdict();row={"snapshot_id":"p1","identity":{"label":data["label"],"temperature_K":float(data["temperature"])},"rate":{"value":float(data["value"]),"unit":data["unit"]},"origin":{"physical_page":page_no,"start":offset+match.start(),"end":offset+match.end(),"quote":match.group(0)}}
   rows.append(row);eid="e"+str(len(rows))
   evidence.append({"evidence_id":eid,"source_snapshot_id":"p1","source_group_id":"g1","locator":{"kind":"text","start":offset+match.start(),"end":offset+match.end()},"quote":match.group(0),"alignment_status":"exact","scope_id":"scope1"})
  offset+=len(page)
 if not rows:raise ValueError("No candidate matched; configure rule or extract manually")
 payload={"documents":[{"document_id":"d1","document_group_id":"g1","source_path":"paper.pdf","source_sha256":hashlib.sha256(pdf.read_bytes()).hexdigest(),"role":"main"}],"parse_snapshots":[{"snapshot_id":"p1","document_id":"d1","text_path":"paper.txt","text_sha256":hashlib.sha256(text.encode()).hexdigest(),"parser_name":"PyMuPDF","parser_version":fitz.VersionBind,"parser_options":{"layout":"plain"}}],"evidence":evidence,"coverage_scopes":[{"scope_id":"scope1","document_id":"d1","pages":list(range(1,len(pages)+1)),"region_ids":["r1"],"inventoried_by":"programmatic_regex","parse_status":"complete","expected_targets":[],"unresolved_regions":[],"shared_parser":True}]}
 write(out/"raw.json",{"records":rows});write(out/"evidence.json",payload)
 write(out/"source-locations.json",[{"record_index":i,**r["origin"]} for i,r in enumerate(rows)])
 return {"status":"candidates_only","records":len(rows),"source_root":str(source),"human_review_required":True}
if __name__=="__main__":
 ap=argparse.ArgumentParser();ap.add_argument("--pdf",required=True);ap.add_argument("--rule",required=True);ap.add_argument("--output-dir",required=True);a=ap.parse_args();print(json.dumps(extract(a.pdf,a.rule,a.output_dir)))
