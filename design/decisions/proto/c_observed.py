"""Observed replacements of gas systems in houses, Tremi 2020 microdata, by tenure and income. Writes a small JSON."""
import json,sys,numpy as np,pandas as pd,warnings; warnings.filterwarnings("ignore")
d=pd.read_csv(sys.argv[1],sep=";",low_memory=False)
w=d.wCal.str.replace(",",".").astype(float) if d.wCal.dtype==object else d.wCal
n=lambda c:pd.to_numeric(d[c],errors="coerce")
q=(d[[c for c in d if c.startswith("Q1_")]].apply(pd.to_numeric,errors="coerce")==51).any(axis=1)
gas=q&(n("Q31bis")==11)
after=np.select([n("Q14bis").isin([11,12]),n("Q14")==2,(n("Q14")==4)|(n("Q14bis")==16),(n("Q14")==3)|(n("Q14bis")==15)],["gas","heat pump","wood","electric"],"")
ten=n("Q100").map({1:"tenant",2:"tenant",3:"owner",4:"owner"}); inc=n("trev").map({1:"1 <18k",2:"2 18-38k",3:"3 >38k"})
O=["gas","heat pump","wood","electric"]; out={}
def tab(name,m):
    x=pd.DataFrame({"a":after[m],"w":w[m]}); x=x[x.a!=""]
    s=[x.w[x.a==o].sum()/x.w.sum() for o in O]; eff=x.w.sum()**2/(x.w**2).sum()
    out[name]={"n":len(x),"n_eff":round(float(eff),1),"share":[round(float(v),5) for v in s]}
for label,m in (("2019",gas&(n("Q6_51")==3)),("2017-2019",gas)):
    tab(label+" all",m)
    for t in ("owner","tenant"): tab(f"{label} {t}",m&(ten==t))
    for i in ("1 <18k","2 18-38k","3 >38k"): tab(f"{label} owner {i}",m&(ten=="owner")&(inc==i))
json.dump(out,open(sys.argv[2],"w"),indent=1); print(json.dumps(out,indent=None).replace("}, ","},\n"))
