"""Spanish household budget survey 2019 -> the full survey (truth) and small tables made from it."""
import zipfile,io,sys,numpy as np,pyarrow as pa,pyarrow.parquet as pq,pyarrow.compute as pc
from pathlib import Path
sys.path.insert(0,"/tmp/claude-0/s/165121685739/scratchpad/synthetic/src")
from tables_fr import write,crossed,HERE
OUT=HERE/"C"
def read(name,cols):
    z=zipfile.ZipFile("/root/.reformlab/validation/ine_epf_2019.zip"); i=zipfile.ZipFile(io.BytesIO(z.read(f"EPF{name}_2019.zip")))
    p=[n for n in i.namelist() if n.endswith(f"md_EPF_{name}_2019.parquet")][0]; return pq.read_table(io.BytesIO(i.read(p)),columns=cols)
def num(c): return np.array([float(x) if x not in (None,""," ") else np.nan for x in c.to_pylist()])
CODES=[("gas","0452"),("oil","0453"),("petrol","07222"),("diesel","07221")]
def survey():
    h=read("hogar",["NUMERO","CCAA","TAMAMU","FACTOR","NMIEMB","UC2","REGTEN","TIPOEDIF","SUPERF","CALEF","FUENCALE","IMPEXAC"]); d={}
    f=num(h["FACTOR"])/1e6; d["weight"]=f; txt=lambda c:np.array([x or "" for x in h[c].to_pylist()])
    d["community"]=txt("CCAA"); size=txt("TAMAMU"); d["town"]=np.select([size=="1",np.isin(size,["2","3"])],["100,000 or more","20,000 to 99,999"],"under 20,000")
    d["people"]=num(h["NMIEMB"]).astype(int); d["persons"]=np.minimum(d["people"],5); d["consumption_units"]=num(h["UC2"])/10
    t=txt("REGTEN"); d["tenure"]=np.select([np.isin(t,["1","2"]),np.isin(t,["3","4"])],["owner","tenant"],"free of charge")
    d["dwelling"]=np.where(np.isin(txt("TIPOEDIF"),["1","2"]),"house","flat"); s=num(h["SUPERF"]); s=np.where(s>0,s,90); d["surface"]=s
    d["surface_band"]=np.array(["under 60 m2","60 to 89 m2","90 to 119 m2","120 m2 or more"])[np.searchsorted([60,90,120],s,side="right")]
    e=txt("FUENCALE"); none=txt("CALEF")!="1"; d["heating"]=np.select([none,e=="1",e=="2",np.isin(e,["3","4"])],["none","electricity","gas","oil or bottled gas"],"wood or other")
    d["income"]=np.maximum(num(h["IMPEXAC"]),0)*12; d["living"]=np.maximum(d["income"]/d["consumption_units"],1)
    g=read("gastos",["NUMERO","CODIGO","GASTO"]); g=g.filter(pc.match_substring_regex(g["CODIGO"],"^(0452|0453|07221|07222)")); code=np.array(g["CODIGO"].to_pylist()); v=num(g["GASTO"])/100
    where={n:i for i,n in enumerate(h["NUMERO"].to_pylist())}; at=np.array([where[n] for n in g["NUMERO"].to_pylist()])
    for n,c in CODES: m=np.array([x.startswith(c) for x in code]); d[n]=np.bincount(at[m],v[m],len(f))/f
    p,q=d["petrol"]>0,d["diesel"]>0; d["motor"]=np.select([p&q,p,q],["both","petrol","diesel"],"none"); d["motor_spending"]=d["petrol"]+d["diesel"]
    o=np.argsort(d["living"],kind="stable"); c=np.cumsum(f[o]); g=np.empty(len(f),int); g[o]=np.minimum((c-f[o]/2)*10//c[-1],9).astype(int)+1; d["income_decile"]=g
    return d
def wq(v,w,q): o=np.argsort(v,kind="stable"); c=(np.cumsum(w[o])-w[o]/2)/w.sum(); return np.interp(q,c,v[o])
def deciles(d,v,key=None,w=None,keep=None):
    w=d["weight"] if w is None else w; keep=np.ones(len(w),bool) if keep is None else keep; out={"from":[],"to":[],"share":[]}; ks=[]
    for k in (np.unique(d[key][keep]) if key else [None]):
        m=keep&(d[key]==k) if key else keep; e=wq(d[v][m],w[m],np.arange(1,10)/10); e=np.maximum.accumulate(e+np.arange(9)*1e-3); b=[np.nan,*e,np.nan]
        for a,c in zip(b[:-1],b[1:]): ks.append(k); out["from"].append(float(a)); out["to"].append(float(c)); out["share"].append(.1)
    return ({key:ks} if key else {})|out
def main(d=None,folder=OUT):
    folder.mkdir(exist_ok=True); d=d or survey(); w=d["weight"]
    for g in (("community",),("community","town"),("persons",),("community","tenure"),("persons","tenure"),("town","dwelling"),("tenure","dwelling"),("dwelling","surface_band"),
              ("dwelling","heating"),("community","heating"),("income_decile","motor"),("persons","motor"),("town","motor"),("income_decile","heating")): write(folder,"_".join(g),crossed(d,list(g)))
    for name,num_,key in (("units_by_persons","consumption_units","persons"),("people_by_persons","people","persons"),("surface","surface","surface_band")):
        a,b=crossed(d,[key],w*d[num_]),crossed(d,[key]); write(folder,name,{key:b[key],"mean":a["count"]/b["count"]})
    P=w*d["people"]; write(folder,"living_all",deciles(d,"living",None,P)); write(folder,"living_persons",deciles(d,"living","persons",P)); write(folder,"living_tenure",deciles(d,"living","tenure",P))
    m=d["motor"]!="none"; write(folder,"motor_all",deciles(d,"motor_spending",None,w,m)); write(folder,"motor_persons",deciles(d,"motor_spending","persons",w,m)); write(folder,"motor_tenth",deciles(d,"motor_spending","income_decile",w,m))
    both=d["motor"]=="both"; write(folder,"petrol_part",{"motor":["none","petrol","diesel","both"],"mean":[0,1,0,float((d["petrol"]*w)[both].sum()/(d["motor_spending"]*w)[both].sum())]})
    H=np.unique(d["heating"]); write(folder,"gas_by_heating",{"heating":H,"mean":[float(np.average(d["gas"][d["heating"]==h],weights=w[d["heating"]==h])) for h in H]}); write(folder,"oil_by_heating",{"heating":H,"mean":[float(np.average(d["oil"][d["heating"]==h],weights=w[d["heating"]==h])) for h in H]})
    print("households",w.sum(),"rows",len(w),"mean income",np.average(d["income"],weights=w)); return d
if __name__=="__main__":
    d=main(); pq.write_table(pa.table({k:v for k,v in d.items()}),HERE/"tables/es_survey.parquet")
    for v in ("gas","oil","petrol","diesel"): print(v,"share buying",np.average(d[v]>0,weights=d["weight"]).round(3),"mean",np.average(d[v],weights=d["weight"]).round(0))
    for k in ("tenure","dwelling","heating","motor","surface_band"): print(k,dict(zip(crossed(d,[k])[k],(crossed(d,[k])["count"]/d["weight"].sum()*100).round(1))))
