"""Who can choose, read in the census (INSEE, RP2023 logement, main homes of mainland France)."""
import sys, pyarrow as pa, pyarrow.compute as pc, pyarrow.parquet as pq
f=pq.ParquetFile(sys.argv[1]); codes=["STOCD","TYPL","CMBL","CHFL","GARL","VOIT"]; parts=[]
for n in range(f.num_row_groups):
    t=f.read_row_group(n,columns=[*codes,"CATL","METRODOM","IPONDL"])
    t=t.filter((pc.field("CATL")=="1")&(pc.field("METRODOM")=="M"))
    parts.append(t.group_by(codes,use_threads=False).aggregate([("IPONDL","sum")]))
t=pa.concat_tables(parts).group_by(codes,use_threads=False).aggregate([("IPONDL_sum","sum")]).to_pylist()
W="IPONDL_sum_sum"
ten=lambda r:{"10":"owner","21":"private tenant","23":"private tenant","22":"social tenant","30":"free"}[r["STOCD"]]
home=lambda r:"house" if r["TYPL"]=="1" else "flat"
def tab(title,key,val,keep=lambda r:True):
    d={}
    for r in t:
        if keep(r): d.setdefault(key(r),{}).setdefault(val(r),0); d[key(r)][val(r)]+=r[W]
    print("\n##",title)
    for k in sorted(d,key=str):
        s=sum(d[k].values()); print(f"{str(k):40s} {s/1e3:8.0f} k ", {v:round(100*x/s,1) for v,x in sorted(d[k].items())})
tot=sum(r[W] for r in t); print("main homes, mainland, k",round(tot/1e3))
tab("tenure by dwelling",home,ten); tab("tenure",lambda r:"all",ten)
tab("reserved parking place (GARL 1 = yes), households with a car",lambda r:(home(r),ten(r)),lambda r:r["GARL"],lambda r:r["VOIT"] not in "0")
tab("reserved parking place, all with a car",lambda r:"all with a car",lambda r:r["GARL"],lambda r:r["VOIT"] not in "0")
tab("reserved parking place by dwelling, with a car",home,lambda r:r["GARL"],lambda r:r["VOIT"] not in "0")
cm={"1":"district","2":"gas","3":"oil","5":"LPG","4":"electricity","6":"other"}; ch={"1":"collective","2":"own boiler","3":"all electric","4":"other means"}
tab("central heating by fuel and dwelling",lambda r:(home(r),cm.get(r["CMBL"],r["CMBL"])),lambda r:ch.get(r["CHFL"],r["CHFL"]))
tab("gas or oil homes: tenure and collective",lambda r:(home(r),ch.get(r["CHFL"])),ten,lambda r:r["CMBL"] in "235")
# who decides alone for gas and oil homes
d={}
for r in t:
    if r["CMBL"] in "235":
        o,h,c=ten(r)=="owner",home(r),r["CHFL"]=="1"
        k="owner of a house" if o and h=="house" else "owner of a flat, own boiler" if o and not c else "owner of a flat, collective" if o else "social tenant" if ten(r)=="social tenant" else "private tenant or free"
        d[k]=d.get(k,0)+r[W]
s=sum(d.values()); print("\n## gas and oil homes, who decides"); print({k:(round(v/1e3),round(100*v/s,1)) for k,v in d.items()})
