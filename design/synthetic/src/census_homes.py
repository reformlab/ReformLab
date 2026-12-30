"""Census 2020, persons -> one row per main home of mainland France (to be used as truth, and as start of run B)."""
import sys, time, resource, numpy as np, pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc
src, out = sys.argv[1:3]
t0=time.time(); f=pq.ParquetFile(src)
keep="LPRM NPERR STOCD TYPL CMBL CHFL SURF ACHLR VOIT DEPT REGION TYPMR AGEREV CS1 IPONDI NUMMI METRODOM CATL".split()
NAMES={}
def small(t):
    # each text code becomes a number of one byte; NAMES keeps the list, sorted
    out={}
    for c in t.column_names:
        if c in ("IPONDI","AGEREV"): out[c]=t[c].to_numpy().astype(np.float64 if c=="IPONDI" else np.int16); continue
        d=t[c].combine_chunks().dictionary_encode(); names=d.dictionary.to_pylist(); known=NAMES.setdefault(c,[])
        known.extend(n for n in names if n not in known)
        out[c]=np.array([known.index(n) for n in names],np.int16)[d.indices.to_numpy()]
    return out
ages=[];heads=[]
prev=None; hid=0
for g in range(f.metadata.num_row_groups):
    t=f.read_row_group(g,columns=["CANTVILLE",*keep])
    t=pa.table({n:(t[n].cast(pa.string()) if pa.types.is_dictionary(t[n].type) else t[n]) for n in t.column_names})
    t=t.filter(pc.not_equal(t["NUMMI"],"Z"))
    key=pc.binary_join_element_wise(t["CANTVILLE"],t["NUMMI"],"-").combine_chunks().dictionary_encode()
    k=key.indices.to_numpy(); first=key.dictionary[k[0]].as_py()
    new=np.r_[first!=prev,k[1:]!=k[:-1]]; h=np.cumsum(new)+hid; hid=int(h[-1]); prev=key.dictionary[k[-1]].as_py()
    age=t["AGEREV"].to_numpy(); ages.append(np.stack([h,(age>=14)]).astype(np.int32))
    m=pc.equal(t["LPRM"],"1").to_numpy(zero_copy_only=False)
    heads.append((small(t.filter(pa.array(m)).select(keep[1:15]+["METRODOM","CATL"])),h[m].astype(np.int32)))
a=np.concatenate(ages,axis=1); n=np.bincount(a[0]); big=np.bincount(a[0],a[1])
h=np.concatenate([x[1] for x in heads]); cols={c:np.concatenate([x[0][c] for x in heads]) for c in heads[0][0]}; del heads
print(len(h),"homes",round(time.time()-t0))
cols["people"]=n[h].astype(np.int16); cols["adults"]=big[h].astype(np.int16)
arrays={c:(pa.DictionaryArray.from_arrays(pa.array(v),pa.array(NAMES[c])) if c in NAMES else pa.array(v)) for c,v in cols.items()}
pq.write_table(pa.table(arrays),out,compression="zstd")
w=cols["IPONDI"]
for c in "METRODOM CATL NPERR STOCD TYPL CMBL CHFL SURF ACHLR VOIT TYPMR CS1 REGION".split():
    s=np.bincount(cols[c],w)/w.sum()*100
    print(c,dict(sorted((k,round(float(v),2)) for k,v in zip(NAMES[c],s))))
print("weights",w.sum(),"peak MB",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024,"s",round(time.time()-t0))
