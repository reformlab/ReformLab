import sys,openpyxl
wb=openpyxl.load_workbook(open(sys.argv[1],"rb"),read_only=True,data_only=True)
n=int(sys.argv[2]) if len(sys.argv)>2 else 6
only=sys.argv[3:] 
for ws in wb.worksheets:
    if only and ws.title not in only: continue
    print("---",ws.title,ws.max_row,ws.max_column)
    for i,r in enumerate(ws.iter_rows(values_only=True)):
        if i>=n: break
        c=[("%.4g"%x if isinstance(x,float) else str(x)[:70]) for x in r if x is not None]
        if c: print("  ",i+1," | ".join(c[:18]))
