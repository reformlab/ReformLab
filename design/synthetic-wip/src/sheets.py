import sys,openpyxl
w=openpyxl.load_workbook(open(sys.argv[1],"rb"),read_only=True,data_only=True)
for s in w.sheetnames:
    r=[c for row in w[s].iter_rows(min_row=1,max_row=4,values_only=True) for c in row if c]
    print(s,"|",str(r[:4])[:260])
