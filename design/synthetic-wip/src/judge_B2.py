import sys; sys.path.insert(0,"/tmp/claude-0/s/165121685739/scratchpad/synthetic/src")
from judge_fr import *; import tables_fr as T, csv
B,R=load(S+f"out/{sys.argv[1]}.parquet"),load(REFP); w=B["w"]; P=w*B["people"]
pub={str(r[0])[:2]:(float(r[2]),float(r[1])) for r in T.sheet(S+"dl/dpe24_7941/file","PassoiresDepartement") if r[0] and str(r[0])[2:5]==" - "}
g=[]; big=np.isin(B["label"],["F","G"])
for d in np.unique(B["department"]):
    m=B["department"]==d
    if d in pub: g.append((d,100*np.average(big[m],weights=w[m]),100*pub[d][0]))
o,p=np.array([x[1] for x in g]),np.array([x[2] for x in g]); print("N1 departments",len(g),"within 3 points",round(100*np.mean(abs(o-p)<=3)),"%, within 5",round(100*np.mean(abs(o-p)<=5)),"mean gap",round(abs(o-p).mean(),1),"correlation",round(np.corrcoef(o,p)[0,1],2),"range ours",o.min().round(1),o.max().round(1),"published",p.min().round(1),p.max().round(1)); print("   worst",sorted([(d,round(a,1),round(b,1)) for d,a,b in g],key=lambda x:-abs(x[1]-x[2]))[:6])
x=next(csv.DictReader(open(S+"../lot9/data/filosofi2019/FILO2019_DISP_Pauvres_METROPOLE.csv"),delimiter=";")); line=.6*quantile(B["living"],P,[.5])[0]; f=lambda m:100*np.average(B["living"][m]<line,weights=P[m])
print("N2 poverty line",round(line),"all",round(f(slice(None)),1),"published",x["TP6019"]); bad=0;n=0
for col,pre in (("household_type","TYM"),("age_group","AGE"),("tenure","TOL")):
    out=[]
    for v,p in T.FILO[col].items():
        k=p.rstrip("_")+"TP6019"; 
        if k not in x: print("no",k); continue
        q=float(x[k]); y=f(B[col]==v); out.append(f"{v} {y:.1f}/{q}"); n+=1; bad+=abs(y-q)>2
    print("  ",col,"; ".join(out))
print("   outside 2 points:",bad,"of",n)
L={"alone":7291.224*9379.455,"one parent":2572.69*11598.323,"couple":11655.622*10415.889,"couple with children":5034.414*12282.8+5670.592*13228.989+2649.434*12925.908,"other":864.447*12303.92}; z=sum(L.values()); lit=B["energy_transport_fuel"]+B["energy_transport_diesel"]; tot=(lit*w).sum()
print("N3 share of motor fuel by type",{k:f"{100*(lit*w)[B['household_type5']==k].sum()/tot:.1f}/{100*v/z:.1f} ({(lit*w)[B['household_type5']==k].sum()/tot/(v/z)-1:+.0%})" for k,v in L.items()})
a,b=tenth_tax(B),tenth_tax(R); print("N4 tax by tenth",a.round(),"REF",b.round(),"gap %",((a/b-1)*100).round(1),"total",round((tax(B)*w).sum()/1e9,2),"REF",round((tax(R)*R["w"]).sum()/1e9,2))
s=dict(zip("123456",(25571,35207,43573,32102,24652,24654))); print("N5 spending by occupation",{k:f"{np.average(B['spending'][B['occupation']==k],weights=w[B['occupation']==k])/v-1:+.1%}" for k,v in s.items()},"mean",round(np.average(B["spending"],weights=w)))
v=dict(zip(("under 30","30 to 39","40 to 49","50 to 59","60 to 69","70 or more"),(71200,225800,334500,401300,378900,346300))); print("N6 mean wealth by age",{k:f"{np.average(B['wealth'][B['age_wealth']==k],weights=w[B['age_wealth']==k])/q-1:+.0%}" for k,q in v.items()},"all",round(np.average(B["wealth"],weights=w)),"published 317100")
print("extra: mean income",f"{np.average(B['income'],weights=w)/37670-1:+.1%}"); q=lambda m,c:np.average(B[c][m],weights=w[m]).round(3)
print("inside each tenth, tax P10 P50 P90"); t=tax(B)
for k in (1,5,10): m=B["income_decile"]==k; print("  ",k,quantile(t[m],w[m],[.1,.5,.9]).round())
own=B["tenure"]=="owner"; print("low-wealth owners",f"{np.average(B['wealth'][own]<30000,weights=w[own]):.1%}","F-G homes heated with gas or oil, owned by the poorest two quintiles:",round(w[big&own&(B['quintile']<=2)&np.isin(B['heating'],['gas','oil'])].sum()/1e3),"thousand")
