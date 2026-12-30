import openpyxl,sys
w=openpyxl.load_workbook(open("dl/srcD/file.xlsx","rb"),read_only=True,data_only=True)
rows=list(w["parc_residences"].iter_rows(values_only=True))
for r in rows[:30]:
    print([c if not isinstance(c,float) else round(c,1) for c in r][:14])
w=openpyxl.load_workbook(open("dl/srcB/file.xlsx","rb"),read_only=True,data_only=True)
for i,r in enumerate(w["2"].iter_rows(values_only=True)):
    if 8<i<14 or 46<i<66: print(i,[c if not isinstance(c,float) else round(c,2) for c in r])
