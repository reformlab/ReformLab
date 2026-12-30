import sys,json,time,resource,hashlib; from pathlib import Path
sys.path.insert(0,"/tmp/claude-0/s/165121685739/scratchpad/synthetic/src")
import pipeline as P, pyarrow.parquet as pq
folder,out=Path(sys.argv[1]),Path(sys.argv[2]); over=json.loads(sys.argv[3]) if len(sys.argv)>3 else {}
d=json.loads((folder/over.get("description","description.json")).read_text())
if "rows" in over: d["start"]["rows"]=over["rows"]
for s in d["steps"]:
    k=next(iter(s.values()))
    if k in over.get("change",{}): s.update(over["change"][k])
for s in d["steps"]:
    if next(iter(s.values()))=="living" and "strength" in over: s["link"]["strength"]=over["strength"]
if "upto" in over: d["steps"]=d["steps"][:1+[next(iter(s.values())) for s in d["steps"]].index(over["upto"])]; d["rules"]=[]
d["steps"]=[s for s in d["steps"] if next(iter(s.values())) not in over.get("drop",[])]
t=time.time(); b=P.Build(d,folder).run(); checks=b.check()
for l in b.log: print(json.dumps(l,ensure_ascii=False))
for c in checks: print(json.dumps(c))
bad=[c["rule"] for c in checks if not c["ok"]]
pq.write_table(b.table(),out,compression="zstd")
print("seconds",round(time.time()-t,1),"peak MB",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024,"rows",len(b.households["household_id"]),"sha",hashlib.sha256(out.read_bytes()).hexdigest()[:16],"BROKEN:" if bad else "all rules kept",bad or "")
json.dump({"log":b.log,"checks":checks,"links":b.links([c for c in ("persons","tenure","income_decile","cars","dwelling","surface_band","heating","km_band","car_fuel") if c in b.households])},open(str(out)+".json","w"),indent=1)
