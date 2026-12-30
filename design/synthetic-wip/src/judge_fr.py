import sys,numpy as np,pyarrow.parquet as pq
S="/tmp/claude-0/s/165121685739/scratchpad/synthetic/"; sys.path.insert(0,S+"src"); sys.path.insert(0,"/home/user/ReformLab/src")
RATE=44.6; CO2={"energy_transport_fuel":2.32,"energy_transport_diesel":2.62,"energy_heating_fuel":2.65,"energy_natural_gas":2.086}
REFP="/tmp/claude-0/s/165121685739/scratchpad/hh2019b/data.parquet"
def load(p):
    t=pq.read_table(p); d={}
    for n in t.column_names:
        c=t[n].combine_chunks()
        if str(c.type) in("string","large_string"): c=c.dictionary_encode()
        if "dictionary" in str(c.type): d[n]=np.array(c.dictionary.to_pylist())[c.indices.to_numpy()]
        else: d[n]=c.to_numpy(zero_copy_only=False)
    d["w"]=d["household_weight"]; return d
def tax(d,cols=CO2): return sum(d[c]*k for c,k in cols.items() if c in d)*RATE/1000
def cross(d,names,w=None):
    w=d["w"] if w is None else w; key=np.array([""]*len(w),dtype="U120"); 
    sizes=[np.unique(d[n],return_inverse=True) for n in names]; code=np.zeros(len(w),np.int64)
    for v,i in sizes: code=code*len(v)+i
    c=np.bincount(code,w); out={}
    for u in np.flatnonzero(c):
        k=[];x=u
        for v,_ in reversed(sizes): x,r=divmod(x,len(v)); k.append(v[r])
        out[tuple(str(z) for z in reversed(k))]=c[u]/w.sum()
    return out
def move(a,b): return 50*sum(abs(a.get(k,0)-b.get(k,0)) for k in set(a)|set(b))
def mean_by(d,v,names):
    n=cross(d,names); m=cross(d,names,d["w"]*v); T=(d["w"]*v).sum()/d["w"].sum(); return {k:m.get(k,0)*T/n[k] for k in n}
def quantile(v,w,q):
    o=np.argsort(v); c=np.cumsum(w[o])/w.sum(); return v[o][np.minimum(np.searchsorted(c,q),len(v)-1)]
def by_tenth(d,f): return np.array([f(d["income_decile"]==k) for k in range(1,11)])
def tenth_tax(d): x=tax(d); return by_tenth(d,lambda m:(x[m]*d["w"][m]).sum()/d["w"][m].sum())
