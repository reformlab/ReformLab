import sys; sys.path.insert(0,"/tmp/claude-0/s/165121685739/scratchpad/synthetic/src")
import tables_fr as T, zipfile, re, glob
f=[x for x in glob.glob("/tmp/claude-0/s/165121685739/scratchpad/synthetic/dl/srcB/*") if zipfile.is_zipfile(x)][0]; z=zipfile.ZipFile(f)
names=re.findall(r'name="([^"]+)" sheetId',z.read("xl/workbook.xml").decode()); print(names)
for n in names[:1]+[x for x in names if "4.2" in x or "4-2" in x]:
    print("##",n)
    for r in T.sheet(f,n)[:60]:
        if any(x is not None for x in r[:9]): print([ (round(x,3) if isinstance(x,float) else x) for x in r[:10]])
