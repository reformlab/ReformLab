"""Read the French sources and write one plain CSV per table. Source by source: nothing generic here."""
import csv, sys, numpy as np, pyarrow.parquet as pq, openpyxl
from pathlib import Path
HERE=Path("/tmp/claude-0/s/165121685739/scratchpad/synthetic"); OUT=HERE/"A"
def write(folder,name,columns):
    keys=list(columns); n=len(columns[keys[0]])
    with (folder/f"{name}.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.writer(f,lineterminator="\n"); w.writerow(keys)
        for i in range(n):
            w.writerow([("" if isinstance(v:=columns[k][i],float) and np.isnan(v) else (f"{v:.10g}" if isinstance(v,(float,np.floating)) else v)) for k in keys])
# --- census 2020, mainland homes ------------------------------------------------------------------
SURF={"1":"under 30 m2","2":"30 to 39 m2","3":"40 to 59 m2","4":"60 to 79 m2","5":"80 to 99 m2","6":"100 to 119 m2","7":"120 m2 or more"}
TEN={"10":"owner","21":"private tenant","22":"social tenant","23":"private tenant","30":"private tenant"}
HEAT={"1":"district","2":"gas","3":"oil","4":"electricity","5":"oil","6":"wood or other"}
def census():
    t=pq.read_table(HERE/"tables/census_homes_2020.parquet"); d={}
    keep=t["METRODOM"].combine_chunks().dictionary.to_pylist().index("M")
    m=t["METRODOM"].combine_chunks().indices.to_numpy()==keep
    def code(c,f):
        # labels and one byte per home: text for 9 million homes would not fit
        a=t[c].combine_chunks(); labels,to=np.unique([f(x) for x in a.dictionary.to_pylist()],return_inverse=True)
        return labels,to.astype(np.int8)[a.indices.to_numpy()[m]]
    d["persons"]=code("NPERR",int); d["tenure"]=code("STOCD",lambda x:TEN[x]); d["dwelling"]=code("TYPL",lambda x:"house" if x=="1" else "flat")
    d["heating"]=code("CMBL",lambda x:HEAT.get(x,"?")); d["surface_band"]=code("SURF",lambda x:SURF[x]); d["cars"]=code("VOIT",int)
    d["period"]=code("ACHLR",str); d["department"]=code("DEPT",str); d["region"]=code("REGION",str); d["family"]=code("TYPMR",str); d["occupation"]=code("CS1",str)
    d["age"]=t["AGEREV"].to_numpy()[m]; d["weight"]=t["IPONDI"].to_numpy()[m]
    people,adults=t["people"].to_numpy()[m],t["adults"].to_numpy()[m]
    d["people"]=people; d["consumption_units"]=1+.5*np.maximum(adults-1,0)+.3*(people-np.maximum(adults,1))
    return d
def crossed(d,names,weights=None):
    w=d["weight"] if weights is None else weights
    sizes=[];code=np.zeros(len(w),np.int64);vals=[]
    for n in names:
        v,i=d[n] if isinstance(d[n],tuple) else np.unique(d[n],return_inverse=True); vals.append(v); code=code*len(v)+i
    c=np.bincount(code,w); u=np.flatnonzero(c); c=c[u]; out={}
    for n,v in reversed(list(zip(names,vals))): u,r=np.divmod(u,len(v)); out[n]=v[r]
    return {**{n:out[n] for n in names},"count":c}
def deciles(row,prefix):
    v=[row[f"{prefix}D{k}19"] if k!=5 else row[f"{prefix}Q219"] for k in range(1,10)]
    return [float(x) if x not in ("","nd","ns") else np.nan for x in v]
def intervals(groups):
    """{(key values): nine deciles} -> from, to, share"""
    rows=[]
    for g,v in groups.items():
        e=[np.nan,*v,np.nan]
        for a,b in zip(e[:-1],e[1:]): rows.append((*g,a,b,0.1))
    return rows
FILO={"tenure":{"owner":"TOL1","social tenant":"TLD2","private tenant":"TLD3"},"size":{k:f"TME{k}" for k in range(1,6)},
      "age_group":{"under 30":"AGE1","30 to 39":"AGE2","40 to 49":"AGE3","50 to 59":"AGE4","60 to 74":"AGE5","75 or more":"AGE6"},
      "household_type":{"man alone":"TYM1","woman alone":"TYM2","couple":"TYM3","couple with children":"TYM4","one parent":"TYM5","other":"TYM6"}}
def filosofi(path):
    return list(csv.DictReader(open(path,encoding="utf-8"),delimiter=";"))
def sheet(path,name):
    return list(openpyxl.load_workbook(open(path,"rb"),read_only=True,data_only=True)[name].iter_rows(values_only=True))
def main():
    d=census(); print("mainland homes",len(d["weight"]),d["weight"].sum())
    given=[("persons",),("persons","tenure"),("persons","cars"),("tenure","cars"),("tenure","dwelling"),("persons","dwelling"),("cars","dwelling"),
           ("dwelling","surface_band"),("persons","surface_band"),("tenure","surface_band"),("dwelling","heating"),("tenure","heating"),("surface_band","heating")]
    for g in given: write(OUT,"_".join(g),crossed(d,list(g)))
    c=crossed(d,["persons"]); u=crossed(d,["persons"],d["weight"]*d["consumption_units"]); write(OUT,"units_by_persons",{"persons":c["persons"],"mean":u["count"]/c["count"]})
    p=crossed(d,["persons"],d["weight"]*d["people"]); write(OUT,"people_by_persons",{"persons":c["persons"],"mean":p["count"]/c["count"]})
    r=filosofi(HERE.parent/"lot9/data/filosofi2019/FILO2019_DISP_METROPOLE.csv")[0]
    def put(name,key,groups):
        rows=intervals(groups); cols=([key] if key else [])+["from","to","share"]
        write(OUT,name,{c:[x[i] for x in rows] for i,c in enumerate(cols)})
    put("living_all",None,{():deciles(r,"")})
    for k in ("tenure","size"): put(f"living_{k}",k,{(v,):deciles(r,pre) for v,pre in FILO[k].items()})
    B=HERE/"dl/srcB/file.xlsx"
    def tenths(name,cols):
        rows=[x for x in sheet(B,name) if isinstance(x[0],str) and "décile" in x[0].strip().lower() and x[0].strip()[0].isdigit()]
        assert len(rows)==10; return np.array([[float(x[c]) for c in cols] for x in rows])
    cars=tenths("1",[1,2,3,4,6,7]); T=np.arange(1,11)
    write(OUT,"tenth_cars",{"income_decile":np.repeat(T,4),"cars":np.tile(np.arange(4),10),"share":cars[:,:4].ravel()})
    allh=[x for x in sheet(B,"1") if x[0]=="Tous ménages"][0]; three=(allh[7]-allh[2]/100-2*allh[3]/100)/(allh[4]/100); print("cars of 3 or more:",three,"households",allh[6])
    write(OUT,"cars_counted",{"cars":[0,1,2,3],"mean":[0,1,2,float(three)]})
    km=tenths("4.2",[1,2,3,4]); edges=[0,5000,10000,15000,60000]
    write(OUT,"tenth_km",{"income_decile":np.repeat(T,4),"from":edges[:-1]*10,"to":edges[1:]*10,"share":km.ravel()/100})
    fine=[x for x in sheet(B,"4.1") if isinstance(x[0],str) and "km/an" in x[0]]; e=[0,2500,5000,7500,10000,12500,15000,17500,20000,25000,30000,60000]; assert len(fine)==11
    write(OUT,"km_all",{"from":e[:-1],"to":e[1:],"share":[float(x[1])/100 for x in fine]})
    fuel=tenths("2",[1,2,3]); F=["petrol","diesel","other"]
    write(OUT,"tenth_fuel",{"income_decile":np.repeat(T,3),"car_fuel":F*10,"share":fuel.ravel()/100})
    f43=sheet(B,"4.3"); rows={x[0].strip().split()[0]:x for x in f43[14:19] if x[0]}; n=[float(rows["Essence"][7]),float(rows["Gazole"][7]),float(rows["Autre"][7])]
    K=["under 5,000","5,000 to 9,999","10,000 to 14,999","15,000 or more"]
    write(OUT,"km_fuel",{"km_band":np.repeat(K,3),"car_fuel":F*4,"count":[float(rows[r][1+k])*n[i]/100 for k in range(4) for i,r in enumerate(("Essence","Gazole","Autre"))]})
    D=[x for x in sheet(HERE/"dl/srcD/file.xlsx","parc_residences") if x[0]=="Tous logements"]; h={}
    names={"Autres énergies":"wood or other","Bois":"wood or other","Chaleur":"district","Electricité hors Pompe à chaleur":"electricity","Electricité Pompe à chaleur":"electricity","Fioul":"oil","GPL":"oil","Gaz naturel":"gas"}
    for x in D:
        if x[1] in names: h[names[x[1]]]=h.get(names[x[1]],0)+float(x[8])
    write(OUT,"heating_2019",{"heating":sorted(h),"count":[h[k] for k in sorted(h)]})
    write(OUT,"surface",{"surface_band":list(SURF.values()),"mean":[25,35,50,70,90,110,140]})
if __name__=="__main__": main()
