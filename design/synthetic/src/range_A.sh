ulimit -v 4000000; cd WORK/synthetic; PY="venv/bin/python -I"
G='"order":["wood or other","district","electricity","oil","gas"]'
for s in -0.4 0.2 0.4; do $PY src/run.py A out/A_link$s.parquet "{\"change\":{\"heating\":{\"link\":{\"to\":\"living\",\"strength\":$s,$G}}}}" | tail -1; done
$PY - <<'P'
import sys; sys.path.insert(0,"WORK/synthetic/src")
from judge_fr import *
b=np.array([.66,1.53]); R=load(REFP); print("REF",tenth_tax(R).round())
ix=lambda d,c:(lambda x:(x/np.average(d[c],weights=d["w"])))(by_tenth(d,lambda m:np.average(d[c][m],weights=d["w"][m]))).round(2)
for n in ("A","A_link-0.4","A_link0.2","A_link0.4","A_poor","A_rich","B2"):
    A=load(S+f"out/{n}.parquet"); print(n.ljust(11),"tax",tenth_tax(A).round(),"gas index",ix(A,"energy_natural_gas"),"oil",ix(A,"energy_heating_fuel")); 
P
