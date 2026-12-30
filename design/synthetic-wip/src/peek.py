import sys; sys.path.insert(0,"/tmp/claude-0/s/165121685739/scratchpad/synthetic/src")
import tables_fr as T, csv, zipfile, re
S="/tmp/claude-0/s/165121685739/scratchpad/synthetic/"
z=zipfile.ZipFile(S+"dl/dpe24_7941/file"); print(re.findall(r'name="([^"]+)" sheetId',z.read("xl/workbook.xml").decode()))
for n in re.findall(r'name="([^"]+)" sheetId',z.read("xl/workbook.xml").decode()):
    if "part" in n.lower():
        for r in T.sheet(S+"dl/dpe24_7941/file",n)[:9]: print(r[:11])
r=T.filosofi(S+"../lot9/data/filosofi2019/FILO2019_DISP_METROPOLE.csv")[0]; print([(k,v) for k,v in r.items() if k.startswith(("TP60","TP6"))], len(r)); print([k for k in r][:12])
for r in T.sheet(S+"dl/wx/f26.xlsx","Figure 2a")[:10]: print(r)
for n in ("tm103",): print([ (r[1],r[2]) for r in csv.reader(open(S+f"dl/bdf_csv/{n}.csv"),delimiter=";") if r[0]=="CTOTALE"])
print([r for r in csv.reader(open(S+"dl/bdf_csv/meta.csv"),delimiter=";") if "PCS" in str(r) or "CSP" in str(r)][:14])
