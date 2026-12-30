import sys,openpyxl
wb=openpyxl.load_workbook(open(sys.argv[1],"rb"),read_only=True,data_only=True)
for ws in wb:
    rows=[r for r in ws.iter_rows(values_only=True)]
    print("==",ws.title,len(rows))
    h=next((i for i,r in enumerate(rows) if sum(hasattr(c,"year") for c in r)>5),None)
    if h is None: print([r[:3] for r in rows[:6]]); continue
    d=rows[h]; k=rows[h+1]
    cols=[i for i,c in enumerate(d) if hasattr(c,"year") and k[i]=="nombre"]
    metro=[r for r in rows[h+2:] if r[0] and not r[1] and isinstance(r[cols[-1]],(int,float))]
    tot=[r for r in metro if "France" in str(r[0]) or "Total" in str(r[0])]
    for r in tot: print(r[0],[(str(d[i])[:10],r[i],round(r[i+1],1)) for i in cols[-9::2]])
    if not tot: print("sum of regions",[(str(d[i])[:10],sum(r[i] for r in metro)) for i in cols[-9::2]],[r[0] for r in metro])
