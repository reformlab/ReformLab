ulimit -v 4000000; cd WORK/synthetic; PY="venv/bin/python -I"
O='"order":["none","electricity","wood or other","oil or bottled gas","gas"]'
for s in 0 0.1 0.2 0.3 0.4 0.5 0.6 0.8 1; do $PY src/run.py C out/t$s.parquet "{\"change\":{\"heating\":{\"link\":{\"to\":\"living\",\"strength\":$s,$O}}}}" >/dev/null; done
$PY - <<'P'
import sys; sys.path.insert(0,"WORK/synthetic/src")
from judge_fr import *
t=pq.read_table(S+"tables/es_survey.parquet"); T={n:t[n].to_numpy(zero_copy_only=False) for n in t.column_names}; T={k:(v.astype(str) if v.dtype==object else v) for k,v in T.items()}; T["w"]=T["weight"]
F={"petrol":2.32/1.29,"diesel":2.62/1.21,"gas":2.086/.75,"oil":2.65/.70}
tt=lambda d:by_tenth(d,lambda m:np.average((sum(d[c]*k for c,k in F.items())*RATE/1000)[m],weights=d["w"][m])); y=tt(T); g=lambda d:by_tenth(d,lambda m:100*np.average(d["heating"][m]=="gas",weights=d["w"][m])).round(0)
print("truth gas %",g(T))
for s in ("0","0.1","0.2","0.3","0.4","0.5","0.6","0.8","1"):
    C=load(S+f"out/t{s}.parquet"); print("strength",s,"to move",round(move(cross(C,("heating","income_decile")),cross(T,("heating","income_decile"))),2),"gas %",g(C),"tax gap %",((tt(C)/y-1)*100).round(0))
P
rm -f out/t*
