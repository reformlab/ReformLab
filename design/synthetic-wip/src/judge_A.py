import sys; sys.path.insert(0,"/tmp/claude-0/s/165121685739/scratchpad/synthetic/src")
from judge_fr import *; import tables_fr as T, openpyxl
A,A0,R=load(S+"out/A.parquet"),load(S+"out/A_census.parquet"),load(REFP)
c=T.census(); cw=c["weight"]
class C(dict): pass
def ctab(names):
    x=T.crossed(c,names); s=x["count"].sum(); return {tuple(str(x[n][i]) for n in names):x["count"][i]/s for i in range(len(x["count"]))}
print("== given tables, % to move (census version)")
for g in T.given if hasattr(T,"given") else [("persons",),("persons","tenure"),("persons","cars"),("tenure","cars"),("tenure","dwelling"),("persons","dwelling"),("cars","dwelling"),("dwelling","surface_band"),("persons","surface_band"),("tenure","surface_band"),("dwelling","heating"),("tenure","heating"),("surface_band","heating")]:
    print(g,round(move(cross(A0,g),ctab(list(g))),2))
print("== set aside, % to move")
for n,g,tol in [("A1",("heating","cars"),5),("A2",("surface_band","cars"),5),("A3",("heating","persons"),5),("A4",("persons","tenure","dwelling"),5),("A5",("dwelling","heating","surface_band","cars"),15),("A6",("persons","tenure","surface_band"),10)]:
    m=move(cross(A0,g),ctab(list(g)));
    # reference points: nothing known beyond each margin
    ct=ctab(list(g)); marg=[{} for _ in g]
    for k,v in ct.items():
        for i,x in enumerate(k): marg[i][x]=marg[i].get(x,0)+v
    ind={k:float(np.prod([marg[i][x] for i,x in enumerate(k)])) for k in __import__("itertools").product(*[list(q) for q in marg])}
    print(n,g,round(m,2),"tolerance",tol,"OK" if m<=tol else "OUT","| margins only:",round(move(ind,ct),1))
rows=T.sheet(S+"dl/dpe24_7941/file","RevenusRésidencesPrincipales"); q={}; k=0
for r in rows:
    if isinstance(r[0],str) and "quintile" in r[0]: k+=1
    elif isinstance(r[0],str) and r[0].startswith("Non"): k=9
    elif k in range(1,6) and isinstance(r[0],str) and r[0].startswith("dont"):
        q[(str(k),{"parc privé":"private tenant","parc social":"social tenant"}.get(r[0].split("(")[-1].strip(")"),"owner"))]=float(r[8] if r[8] else 0)
s=sum(q.values()); q={a:b/s for a,b in q.items()}; A["quintile"]=(A["income_decile"]+1)//2; R["quintile"]=(R["income_decile"]+1)//2
def as3(d): d=dict(d); d["tenure"]=np.where(d["tenure"]=="free of charge","private tenant",d["tenure"]); return d
print("A7 quintile x tenure",round(move(cross(A,("quintile","tenure")),q),2),"tolerance 5 | REF against the same table:",round(move(cross(as3(R),("quintile","tenure")),q),2))
print({k:(round(v*100,1),round(cross(A,("quintile","tenure"))[k]*100,1)) for k,v in q.items()})
print("A8 mean income",round(np.average(A["income"],weights=A["w"])),"against 37670",f"{np.average(A['income'])/37670-1:+.1%}")
tA,tR=tenth_tax(A),tenth_tax(R); print("A9 tax by tenth   A",tA.round()," REF",tR.round(),"gap %",((tA/tR-1)*100).round(1),"total Md",round((tax(A)*A["w"]).sum()/1e9,2),round((tax(R)*R["w"]).sum()/1e9,2))
def ratio(d): x=tax(d); return by_tenth(d,lambda m:quantile(x[m],d["w"][m],.9)/quantile(x[m],d["w"][m],.5))
print("A10 P90/P50 by tenth A",ratio(A).round(2)," REF",ratio(R).round(2),"gap %",((ratio(A)/ratio(R)-1)*100).round(0))
def rc(d): d=dict(d); d["cars"]=np.minimum(d["cars"],3); d["heating"]=np.where(np.isin(d["heating"],["gas","oil"]),d["heating"],"other"); return as3(d)
Ac,Rc=rc(A),rc(R); mA,mR,n=mean_by(Ac,tax(A),("heating","cars")),mean_by(Rc,tax(R),("heating","cars")),cross(Rc,("heating","cars"))
print("A11",{k:(round(mA[k]),round(mR[k]),f"{mA[k]/mR[k]-1:+.0%}") for k in sorted(n) if n[k]>.02})
sh=lambda d,x:100*np.average(tax(d)/np.maximum(d["income"],1)>x,weights=d["w"])
print("A12 tax above 1 % of income",round(sh(A,.01),1),round(sh(R,.01),1))
print("== A against REF, dimension by dimension, % to move")
P=lambda d:dict(d,persons=np.minimum(d["persons"],6))
Ac,Rc=P(Ac),P(Rc); D=("persons","tenure","cars","dwelling","surface_band","heating","income_decile")
for i,a in enumerate(D): print(a.ljust(14),round(move(cross(Ac,(a,)),cross(Rc,(a,))),1)," ".join(f"{b}:{move(cross(Ac,(a,b)),cross(Rc,(a,b))):.1f}" for b in D[i+1:]))
print("mean income by persons",{k[0]:(round(v),round(mean_by(Rc,R['income'],('persons',))[k])) for k,v in mean_by(Ac,A['income'],('persons',)).items()})
