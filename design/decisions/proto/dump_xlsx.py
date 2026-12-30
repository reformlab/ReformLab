"""Print sheets of an xlsx file: dump_xlsx.py FILE [regex on sheet name or content]"""
import sys, re, openpyxl
wb=openpyxl.load_workbook(open(sys.argv[1],"rb"),read_only=True,data_only=True)
pat=re.compile(sys.argv[2],re.I) if len(sys.argv)>2 else None
for ws in wb.worksheets:
    rows=[[("" if v is None else (f"{v:.4g}" if isinstance(v,float) else str(v).replace("\n"," "))) for v in r] for r in ws.iter_rows(values_only=True)]
    rows=[r for r in rows if any(r)]
    head=" ".join(" ".join(r) for r in rows[:4])
    if pat and not pat.search(ws.title+" "+head):
        if len(sys.argv)>3: print("--",ws.title,"|",head[:150])
        continue
    print("=====",ws.title)
    for r in rows[:int(sys.argv[4]) if len(sys.argv)>4 else 60]:
        while r and not r[-1]: r.pop()
        print(" | ".join(r)[:300])
