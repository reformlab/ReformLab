import sys; sys.path.insert(0,"/tmp/claude-0/s/165121685739/scratchpad/synthetic/src")
from judge_fr import *; import tables_fr as T, csv
B,R=load(S+f"out/{sys.argv[1] if len(sys.argv)>1 else 'B'}.parquet"),load(REFP); w=B["w"]; B["quintile"]=(B["income_decile"]+1)//2
rows=T.sheet(S+"dl/dpe24_7941/file","RevenusRésidencesPrincipales"); k=0; q={}; tot={}
for r in rows:
    n=r[0] if isinstance(r[0],str) else ""
    if "quintile" in n: k+=1; tot[k]=[float(x or 0) for x in r[1:8]]
    elif n.startswith("Non"): k=9
    elif k in range(1,6) and n.startswith("dont"):
        t={"parc privé":"private tenant","parc social":"social tenant"}.get(n.split("(")[-1].strip(")"),"owner")
        for l,x in zip("ABCDEFG",r[1:8]): q[(str(k),t,l)]=float(x or 0)
s=sum(q.values()); q={a:b/s for a,b in q.items()}
fg=lambda m:100*np.average(np.isin(B["label"][m],["F","G"]),weights=w[m])
print("B1 F+G by quintile: published",[round(100*sum(tot[i][5:])/sum(tot[i]),1) for i in range(1,6)],"ours",[round(fg(B["quintile"]==i),1) for i in range(1,6)])
print("B2 label x quintile x tenure",round(move(cross(B,("quintile","tenure","label")),q),2)); print("   quintile x tenure alone",round(move(cross(B,("quintile","tenure")),{(a,b):sum(v for z,v in q.items() if z[:2]==(a,b)) for a,b,_ in q}),2))
for t in ("owner","social tenant","private tenant"):
    print("   F+G,",t,"published",[round(100*(q[(str(i),t,"F")]+q[(str(i),t,"G")])/sum(q[(str(i),t,l)] for l in "ABCDEFG"),1) for i in range(1,6)],"ours",[round(fg((B["quintile"]==i)&(B["tenure"]==t)),1) for i in range(1,6)])
r=T.filosofi(S+"../lot9/data/filosofi2019/FILO2019_DISP_METROPOLE.csv")[0]; P=w*B["people"]
for v,p in T.FILO["household_type"].items():
    m=B["household_type"]==v; o=quantile(B["living"][m],P[m],[.1,.5,.9]); d=np.array(T.deciles(r,p))[[0,4,8]]; print("B3",v.ljust(21),"ours",o.round(),"published",d,"gap %",((o/d-1)*100).round(1))
F=[x for x in T.filosofi(S+"dl/filo2019/FILO2019_DISP_DEP.csv") if not x["CODGEO"].startswith("97")]; g=[]; small=0
for x in F:
    for v,p in T.FILO["household_type"].items():
        d=x[f"{p}Q219"]; m=(B["department"]==x["CODGEO"])&(B["household_type"]==v)
        if d in("","nd","ns") or m.sum()<30: small+=1; continue
        g.append((x["CODGEO"],v,quantile(B["living"][m],P[m],.5)/float(d)-1,m.sum()))
a=np.array([z[2] for z in g]); print("B4 cells",len(a),"left out (under 30 rows)",small,"within 5 %",round(np.mean(abs(a)<=.05)*100,1),"within 10 %",round(np.mean(abs(a)<=.1)*100,1),"| without 'other'",round(np.mean(abs(np.array([z[2] for z in g if z[1]!='other']))<=.05)*100,1))
pub=np.array([.6874,.8767,1.032,1.1878,1.2534,1.3685,1.4751,1.4538,1.5452,1.4523]); c=np.array([0,1,2,3.259])[B["cars"]]; o=by_tenth(B,lambda m:np.average(c[m],weights=w[m])); print("B5 cars per household ours",o.round(2),"EMP",pub,"gap %",((o/pub-1)*100).round(1),"mean",round(np.average(c,weights=w),3))
b={x["STATUT"]:float(x["CONSO"]) for x in csv.DictReader(open(S+"dl/bdf_csv/tm107.csv"),delimiter=";") if x["NOMENCLATURE"]=="CTOTALE"}; col="tenure"
for t,n in (("P","owner"),("L",None)):
    m=(B["tenure"]=="owner") if n else (B["tenure"]!="owner"); print("B6 spending",n or "tenants","ours",[round(np.average(B["spending"][m&(B["quintile"]==i)],weights=w[m&(B["quintile"]==i)])) for i in range(1,6)],"published",[b[f"{t}{i}"] for i in range(1,6)],"all:",f"{np.average(B['spending'][m],weights=w[m])/b[t]-1:+.1%}")
b={x["AGPR"]:float(x["CONSO"]) for x in csv.DictReader(open(S+"dl/bdf_csv/tm102.csv"),delimiter=";") if x["NOMENCLATURE"]=="CTOTALE"}; e=[0,25,35,45,55,65,75,200]
print("B6 spending by age",[f"{np.average(B['spending'][m],weights=w[m])/b[str(i+1)]-1:+.1%}" for i in range(7) for m in [(B["age"]>=e[i])&(B["age"]<e[i+1])]],"all",b["TOT"],round(np.average(B["spending"],weights=w)))
W={"Agriculteur":["1"],"Artisan, commerçant, chef d'entreprise":["2"],"Profession intermédiaire":["4"],"Employé":["5"],"Ouvrier (qualifié et non qualifié)":["6"]}; at={str(x[0]).strip():x for x in T.sheet(S+"dl/wx/f26.xlsx","Tableau complémentaire 1")}
for k,v in {**W,"Cadre":["3"]}.items(): m=np.isin(B["occupation"],v); print("B7 wealth, median",k,round(quantile(B["wealth"][m],w[m],.5)),"published",at[k][3],f"{quantile(B['wealth'][m],w[m],.5)/float(at[k][3])-1:+.0%}")
m=B["occupation"]=="7"; print("   retired",round(quantile(B["wealth"][m],w[m],.5)),"published between 152,400 and 425,300; owners",round(quantile(B["wealth"][B["tenure"]=="owner"],w[B["tenure"]=="owner"],.5)),"tenants",round(quantile(B["wealth"][B["tenure"]!="owner"],w[B["tenure"]!="owner"],.5)),"mean of all",round(np.average(B["wealth"],weights=w)),"published 317100")
x,y=tenth_tax(B),tenth_tax(R); print("B8 tax by tenth ours",x.round(),"REF",y.round(),"gap %",((x/y-1)*100).round(1),"total Md",round((tax(B)*w).sum()/1e9,2),"OFCE",[96,123,138,152,168,192,195,206,241,250])
print("B9 mean income",round(np.average(B["income"],weights=w)),f"{np.average(B['income'],weights=w)/37670-1:+.1%}","income tenth limits",quantile(B["living"],P,np.arange(1,10)/10).round())
def rc(d): d=dict(d); d["cars"]=np.minimum(d["cars"],3); d["persons"]=np.minimum(d["persons"],6); d["heating"]=np.where(np.isin(d["heating"],["gas","oil"]),d["heating"],"other"); d["tenure"]=np.where(d["tenure"]=="free of charge","private tenant",d["tenure"]); return d
Bc,Rc=rc(B),rc(R); D=("persons","tenure","cars","dwelling","surface_band","heating","income_decile","department")
for i,a in enumerate(D): print(a.ljust(14),round(move(cross(Bc,(a,)),cross(Rc,(a,))),1)," ".join(f"{b}:{move(cross(Bc,(a,b)),cross(Rc,(a,b))):.1f}" for b in D[i+1:]))
