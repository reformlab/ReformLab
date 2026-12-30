"""Tables of the rich population: homes of the census, incomes by department, energy labels, donors, spending, wealth."""
import sys; sys.path.insert(0,"/tmp/claude-0/s/165121685739/scratchpad/synthetic/src")
from tables_fr import *; import pyarrow as pa, re
from judge_fr import load,REFP
OUT=HERE/"B"; IDF=["75","77","78","91","92","93","94","95"]
SM={"under 30 m2":"under 30","30 to 39 m2":"30 to 59","40 to 59 m2":"30 to 59","60 to 79 m2":"60 to 99","80 to 99 m2":"60 to 99","100 to 119 m2":"100 or more","120 m2 or more":"100 or more"}
REG={"11":"Île-de-France","24":"Centre-Val de Loire","27":"Bourgogne-Franche-Comté","28":"Normandie","32":"Hauts-de-France","44":"Grand Est","52":"Pays de la Loire","53":"Bretagne","75":"Nouvelle-Aquitaine","76":"Occitanie","84":"Auvergne-Rhône-Alpes","93":"Provence-Alpes-Côte d'Azur","94":"Corse"}
FAM={"11":"man alone","12":"woman alone","20":"other","31":"one parent","32":"one parent","41":"couple","42":"couple","43":"couple","44":"couple with children"}
def main():
    d=census(); cols={}
    fam=d["family"]; print("TYPMR",fam[0], np.round(np.bincount(fam[1],d["weight"])/d["weight"].sum()*100,1))
    # TYPMR 41 to 44: couples by number who work. Children are not in this code: look at the persons
    u=np.unique(list(FAM.values())); to=np.array([list(u).index(FAM.get(x,"other")) for x in fam[0]],np.int8); i=to[fam[1]]
    C,K=list(u).index("couple"),list(u).index("couple with children"); i[(i==C)&(d["people"]>2)]=K; i[(i==K)&(d["people"]<=2)]=C
    for n in ("tenure","dwelling","heating","surface_band","period","department","region","occupation"): cols[n]=pa.DictionaryArray.from_arrays(pa.array(d[n][1]),pa.array(d[n][0].astype(str)))
    cols["household_type"]=pa.DictionaryArray.from_arrays(pa.array(i),pa.array(u))
    cols["persons"]=pa.array(d["persons"][0][d["persons"][1]].astype(np.int64)); cols["cars"]=pa.array(d["cars"][0][d["cars"][1]].astype(np.int64))
    for n in ("people","consumption_units","age","weight"): cols[n]=pa.array(d[n])
    pq.write_table(pa.table(cols),OUT/"homes.parquet",compression="zstd")
    # living standard, by department
    F=filosofi(HERE/"dl/filo2019/FILO2019_DISP_DEP.csv"); F=[r for r in F if not r["CODGEO"].startswith("97")]; print("departments",len(F))
    def dep(name,key,mods):
        c={"department":[],**({key:[]} if key else {}),"from":[],"to":[],"share":[]}
        for r in F:
            for v,p in mods.items():
                for x in intervals({():deciles(r,p)}): c["department"].append(r["CODGEO"]); key and c[key].append(v); [c[k].append(y) for k,y in zip(("from","to","share"),x)]
        write(OUT,name,c)
    dep("living_all",None,{None:""}); dep("living_tenure","tenure",FILO["tenure"]); dep("living_size","size",FILO["size"]); dep("living_age","age_group",FILO["age_group"])
    # year of construction: the census has 7 periods, the labels 7 others
    E=[1850,1919,1946,1971,1991,2006,2018,2023]; P=[str(k) for k in range(1,8)]; p=crossed(d,["period"]); s=p["count"]/p["count"].sum(); assert list(p["period"])==P
    write(OUT,"year_all",{"from":E[:-1],"to":E[1:],"share":s}); r=[(q,E[i],E[i+1],float(i==j)) for j,q in enumerate(P) for i in range(7)]; write(OUT,"year_period",{k:[x[i] for x in r] for i,k in enumerate(("period","from","to","share"))})
    # labels on 1 January 2024
    X=HERE/"dl/dpe24_7941/file"; L=list("ABCDEFG")
    def lab(rows,key): c={k:[] for k in (*key,"label","count")}; [([c[k].append(v) for k,v in zip(key,g)],c["label"].append(l),c["count"].append(float(n or 0))) for g,ns in rows for l,n in zip(L,ns)]; return c
    R=[x for x in sheet(X,"LogementsRésidencesPrincipales") if isinstance(x[0],str) and isinstance(x[1],(int,float))]; at={x[0].strip():x[1:8] for x in R}
    pick=lambda m,k,n:write(OUT,n,lab([((v,),at[t]) for t,v in m.items()],[k]))
    pick({"Appartement":"flat","Maison individuelle":"house"},"dwelling","label_dwelling")
    pick({"Moins de 30 m²":"under 30","De 30 à moins de 60 m²":"30 to 59","De 60 à moins de 100 m²":"60 to 99","Plus de 100 m²":"100 or more"},"surface_label","label_surface")
    pick({"Avant 1948":"before 1948","De 1948 à 1974":"1948 to 1974","De 1975 à 1988":"1975 to 1988","De 1989 à 2000":"1989 to 2000","De 2001 à 2005":"2001 to 2005","De 2006 à 2012":"2006 to 2012","De 2013 à 2022":"2013 to 2022"},"built","label_built")
    pick({"Électricité":"electricity","Gaz":"gas","Fioul et autres produits pétroliers":"oil","Bois et réseau de chaleur":"wood or district"},"energy_label","label_energy")
    t=None; rows=[]
    for x in sheet(X,"OccupantsRésidencesPrincipales"):
        n=x[0] if isinstance(x[0],str) else ""
        if n.startswith("Locataire (parc privé"): t="private tenant"
        elif n.startswith("Locataire (parc social"): t="social tenant"
        elif n.startswith("Propriétaire"): t="owner"
        elif n.startswith("dont") and t: rows.append(((t,"flat" if "appart" in n else "house"),x[1:8]))
    assert len(rows)==6; write(OUT,"label_tenure",lab(rows,["tenure","dwelling"]))
    back={v:k for k,v in REG.items()}; rows=[((back[x[0].strip()],),x[1:8]) for x in sheet(X,"RégionRésidencesPrincipales") if isinstance(x[0],str) and x[0].strip() in back]; assert len(rows)==13; write(OUT,"label_region",lab(rows,["region"]))
    # donors: the households of the mobility survey, once each
    r=load(REFP); _,first,i=np.unique(r["survey_household"],return_index=True,return_inverse=True); g=lambda n:r[n][first]
    don={"weight":np.bincount(i,r["w"]),"cars":np.minimum(g("cars"),3),"income_decile":g("income_decile"),"age_band":g("age_band"),"size":np.minimum(g("persons"),5),"paris":np.where(np.isin(g("department"),IDF),"1","0"),
         "energy_transport_fuel":g("energy_transport_fuel"),"energy_transport_diesel":g("energy_transport_diesel"),"main_car_energy":g("main_car_energy").astype(str),"survey_household":g("survey_household")}
    pq.write_table(pa.table(don),OUT/"donors.parquet",compression="zstd"); print("donors",len(first))
    # spending of 2017
    b=lambda n:{x[1]:float(x[2]) for x in csv.reader(open(HERE/f"dl/bdf_csv/{n}.csv"),delimiter=";") if x[0]=="CTOTALE" and x[1]!="TOT"}
    s=b("tm106"); write(OUT,"spending_tenth",{"income_decile":list(range(1,11)),"mean":[s[str(k)] for k in range(1,11)]})
    s=b("tm105"); write(OUT,"spending_type",{"household_type5":["alone","one parent","couple","couple with children","other"],"mean":[s[str(k)] for k in range(1,6)]})
    # gross wealth of 2021
    def quant(name,sh,labels,key,col):
        c={**({key:[]} if key else {}),"from":[],"to":[],"share":[]}; at={str(x[0]).strip():x for x in sh}
        for k,v in labels.items():
            x=at[k]; e=[np.nan,float(x[2]),float(x[3]),float(x[4]),np.nan]
            for a,z,q in zip(e[:-1],e[1:],(.1,.4,.4,.1)): key and c[key].append(v); c["from"].append(a); c["to"].append(z); c["share"].append(q)
        write(OUT,name,c)
    W=HERE/"dl/wx/f26.xlsx"; dec=[float(x[1]) for x in sheet(W,"Figure 1")[3:14]]; e=[np.nan,*dec,np.nan]; q=[.1]*9+[.05,.04,.01]; write(OUT,"wealth_all",{"from":[float(x) for x in e[:-1]],"to":[float(x) for x in e[1:]],"share":q})
    quant("wealth_age",sheet(W,"Figure 2a"),{"Moins de 30 ans":"under 30","30 à 39 ans":"30 to 39","40 à 49 ans":"40 to 49","50 à 59 ans":"50 to 59","60 à 69 ans":"60 to 69","70 ans ou plus":"70 or more"},"age_wealth",None)
    quant("wealth_income",sheet(W,"Figure 2b"),{"Inférieur au 1er quartile":1,"Du 1er au 2e quartile":2,"Du 2e au 3e quartile":3,"Supérieur au 3e quartile":4},"income_quarter",None)
main()
def second():
    d=None
    F=filosofi(HERE/"dl/filo2019/FILO2019_DISP_DEP.csv"); F=[r for r in F if not r["CODGEO"].startswith("97")]; c={"department":[],"household_type":[],"from":[],"to":[],"share":[]}
    for r in F:
        for v,p in FILO["household_type"].items():
            for x in intervals({():deciles(r,p)}): [c[k].append(y) for k,y in zip(c,(r["CODGEO"],v,*x))]
    print("missing deciles by type:",len({(a,b) for a,b,x,y in zip(c["department"],c["household_type"],c["from"],c["to"]) if x!=x and y!=y}))
    write(OUT,"living_type",c)
    X=HERE/"dl/dpe24_7941/file"; k=0; o={"quintile":[],"tenure":[],"label":[],"count":[]}
    for r in sheet(X,"RevenusRésidencesPrincipales"):
        n=r[0] if isinstance(r[0],str) else ""
        if "quintile" in n: k+=1
        elif n.startswith("Non"): k=9
        elif k<6 and n.startswith("dont"):
            t={"parc privé":"private tenant","parc social":"social tenant"}.get(n.split("(")[-1].strip(")"),"owner")
            for l,x in zip("ABCDEFG",r[1:8]): [o[a].append(b) for a,b in zip(o,(k,t,l,float(x or 0)))]
    assert len(o["label"])==105; write(OUT,"label_quintile",o)
    at={str(x[0]).strip():x for x in sheet(HERE/"dl/wx/f26.xlsx","Tableau complémentaire 1")}; c={"occupation":[],"from":[],"to":[],"share":[]}
    for v,n in {"1":"Agriculteur","2":"Artisan, commerçant, chef d'entreprise","3":"Cadre","4":"Profession intermédiaire","5":"Employé","6":"Ouvrier (qualifié et non qualifié)"}.items():
        x=at[n]; e=[np.nan,float(x[2]),float(x[3]),float(x[4]),np.nan]
        for a,b,q in zip(e[:-1],e[1:],(.1,.4,.4,.1)): [c[k].append(y) for k,y in zip(c,(v,a,b,q))]
    write(OUT,"wealth_occupation",c)
    b=lambda n:{x[1]:float(x[2]) for x in csv.reader(open(HERE/f"dl/bdf_csv/{n}.csv"),delimiter=";") if x[0]=="CTOTALE" and x[1]!="TOT"}
    s=b("tm107"); write(OUT,"spending_tenure",{"quintile":list(range(1,6))*2,"owns":["yes"]*5+["no"]*5,"mean":[s[f"P{i}"] for i in range(1,6)]+[s[f"L{i}"] for i in range(1,6)]})
    s=b("tm102"); write(OUT,"spending_age",{"age_spending":["under 25","25 to 34","35 to 44","45 to 54","55 to 64","65 to 74","75 or more"],"mean":[s[str(i)] for i in range(1,8)]})
second()
