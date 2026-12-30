"""Declared barriers and financing in the open microdata of Tremi 2020 (SDES, media 4899): houses, mainland France, weights wCal."""
import sys,pandas as pd,numpy as np,warnings; warnings.filterwarnings("ignore")
d=pd.read_csv(sys.argv[1],sep=";",low_memory=False).copy()
if d.wCal.dtype==object: d["wCal"]=d.wCal.str.replace(",",".").astype(float)
num=lambda c:pd.to_numeric(d[c],errors="coerce")
d["ten"]=num("Q100").map({1:"HLM",2:"private tenant",3:"owner, loan",4:"owner, no loan"}); d["inc"]=num("trev").map({1:"<18k",2:"18-38k",3:">38k"}).fillna("no answer")
def share(mask,cols,code): 
    return (sum((num(c)==code) for c in cols)>0)&mask
def tab(title,base,items,by):
    print("\n##",title,"n",int(base.sum())); 
    for g,x in d[base].groupby(by): print(f"  {str(g):32s} n={len(x):6d} ",{k:round(100*x.wCal[v[x.index]].sum()/x.wCal.sum(),1) for k,v in items.items()})
    x=d[base]; print("  all",{k:round(100*x.wCal[v[x.index]].sum()/x.wCal.sum(),1) for k,v in items.items()})
Q2=["Q2_1","Q2_2"]; Q51=[f"Q51_{i}" for i in range(1,7)]
b2=(num("Q2_1").notna()); it={n:share(b2,Q2,c) for n,c in {"money":4,"not sure it pays":5,"no wish/time":3,"no need":10,"tenant":9,"does not know how":7,"not thought":1,"leaving":8}.items()}
print("Q2_1 value counts",num("Q2_1").value_counts().to_dict())
tab("Q2 why no insulation or no works",b2,it,"inc"); tab("same",b2,it,"ten"); tab("same, owners by income",b2&d.ten.str.startswith("owner"),it,"inc")
b5=(sum(num(c).notna() for c in Q51)>0); print("Q51 counts",{c:num(c).value_counts().to_dict() for c in Q51[:2]})
isone=num("Q51_1").dropna().isin([0,1]).all()
it={n:((num(f"Q51_{i}")==1)&b5 if isone else share(b5,Q51,i)) for i,n in enumerate(["no wish","money","not sure it pays","too complex","leaving","tenant"],1)}
tab("Q51 why the works left are not planned, owners",b5&d.ten.str.startswith("owner"),it,"inc")
q1=[c for c in d if c.startswith("Q1_")]; q=d[q1].apply(pd.to_numeric,errors="coerce"); has=lambda *c:q.isin(c).any(axis=1)
done=num("Q71_1").notna(); Q71=[f"Q71_{i}" for i in range(1,9)]
it={n:share(done,Q71,c) for n,c in {"none":23,"tax credit":1,"eco-PTZ":2,"VAT":3,"CEE":4,"Anah":5}.items()}
tab("Q71 aid used, owners who did works",done&d.ten.str.startswith("owner"),it,"inc")
h=done&has(51)&d.ten.str.startswith("owner"); tab("Q71, owners who replaced heating",h,it,"inc")
f=sum(num(f"Q74_{i}").notna() for i in range(1,10))>0; Q74=[f"Q74_{i}" for i in range(1,10)]
print("Q74 values",num("Q74_1").value_counts().to_dict(),num("Q74_9").value_counts().to_dict())
it={n:share(f,Q74,c) for n,c in {"eco-PTZ":1,"home loan":2,"consumer loan":3,"other loan":4,"supplier credit":5,"gift":8,"own money":9}.items()}
tab("Q74 how paid, owners",f&d.ten.str.startswith("owner"),it,"inc")
Q3=["Q3_1","Q3_2","Q3_3"]; b=(num("Q3_1").notna()); it={n:share(b,Q3,c) for n,c in {"breakdown":1,"aid available":2,"bought home":6,"landlord or co-owners":8,"nothing":9}.items()}
tab("Q3 what triggered, heating replaced",b&has(51),it,"ten"); tab("Q3, roof insulated (11,13,14)",b&has(11,13,14)&~has(51),it,"ten"); tab("Q3, walls insulated",b&has(21,23)&~has(51),it,"ten")
n19=lambda codes:(sum((num(f"Q6_{c}")==3) for c in codes if f"Q6_{c}" in d)>0)
for name,codes in {"roof":[11,13,14,15],"walls":[21,23],"floor":[31],"windows":[41],"heating":[51]}.items():
    m=n19(codes); print(name,"finished in 2019, % of houses",round(100*d.wCal[m].sum()/d.wCal.sum(),2),{t:round(100*x.wCal[m[x.index]].sum()/x.wCal.sum(),2) for t,x in d.groupby("ten")},{t:round(100*x.wCal[m[x.index]].sum()/x.wCal.sum(),2) for t,x in d.groupby("inc")})
