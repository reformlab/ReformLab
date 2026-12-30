import sys; sys.path.insert(0,"/tmp/claude-0/s/165121685739/scratchpad/synthetic/src")
from judge_fr import *
import pyarrow as pa, tables_es as E
from pathlib import Path
F={"petrol":2.32/1.29,"diesel":2.62/1.21,"gas":2.086/.75,"oil":2.65/.70}  # kg of CO2 for one euro: approximate prices, the same on both sides
tx=lambda d:sum(d[c]*k for c,k in F.items())*RATE/1000
t=pq.read_table(S+"tables/es_survey.parquet"); T={n:t[n].to_numpy(zero_copy_only=False) for n in t.column_names}; T={k:(v.astype(str) if v.dtype==object else v) for k,v in T.items()}; T["w"]=T["weight"]
C,Hi,Lo=(load(S+f"out/C{x}.parquet") for x in ((sys.argv[1] if len(sys.argv)>1 else ""),"_rich","_poor"))
half=lambda s:{k:v[s::2] for k,v in T.items()}
h0,h1=half(0),half(1)
tt=lambda d:(lambda x:by_tenth(d,lambda m:np.average(x[m],weights=d["w"][m])))(tx(d))
def redo(d):  # tenths inside a half
    o=np.argsort(d["living"],kind="stable"); c=np.cumsum(d["w"][o]); g=np.empty(len(o),int); g[o]=np.minimum((c-d["w"][o]/2)*10//c[-1],9).astype(int)+1; return dict(d,income_decile=g)
h0,h1=redo(h0),redo(h1)
for n,g,tol in (("C1",("heating","income_decile"),5),("C2",("tenure","heating","persons"),10)):
    m=move(cross(C,g),cross(T,g)); print(n,g,round(m,2),"tolerance",tol,"OK" if m<=tol else "OUT","| two halves of the survey:",round(move(cross(h0,g),cross(h1,g)),2))
a,b=(mean_by(d,d["motor_spending"],("persons",)) for d in (C,T)); print("C3",{k[0]:(round(a[k]),round(b[k]),f"{a[k]/b[k]-1:+.0%}") for k in b})
x,y,r,p=tt(C),tt(T),tt(Hi),tt(Lo); print("C4 ours ",x.round(1)); print("   truth",y.round(1)); print("   gap %",((x/y-1)*100).round(1),"mean of all",round(x.mean()/y.mean()*100-100,1),"| halves",((tt(h0)/tt(h1)-1)*100).round(1))
ra=lambda d:(lambda x:by_tenth(d,lambda m:quantile(x[m],d["w"][m],.9)/quantile(x[m],d["w"][m],.5)))(tx(d))
print("C5 P90/P50 ours",ra(C).round(2),"truth",ra(T).round(2),"gap %",((ra(C)/ra(T)-1)*100).round(0))
lo,hi=np.minimum(r,p),np.maximum(r,p); print("C6 rich",r.round(0),"poor",p.round(0),"truth inside",int(((y>=lo-1e-9)&(y<=hi+1e-9)).sum()),"of 10")
sh=lambda d:100*np.average(tx(d)/np.maximum(d["income"],1)>.01,weights=d["w"]); print("tax above 1 % of income",round(sh(C),1),round(sh(T),1),"mean income",round(np.average(C["income"],weights=C["w"])),round(np.average(T["income"],weights=T["w"])))
hh=lambda d:(lambda x:by_tenth(d,lambda m:np.average(x[m],weights=d["w"][m])))((d["gas"]*F["gas"]+d["oil"]*F["oil"])*RATE/1000); print("heating only ours",hh(C).round(1),"truth",hh(T).round(1))
D=("community","town","persons","tenure","dwelling","surface_band","heating","motor","income_decile")
print("== every pair, % to move | halves of the survey")
for i,a in enumerate(D): print(a.ljust(14)," ".join(f"{b}:{move(cross(C,(a,b)),cross(T,(a,b))):.1f}|{move(cross(h0,(a,b)),cross(h1,(a,b)))/2:.1f}" for b in D[i+1:]))
