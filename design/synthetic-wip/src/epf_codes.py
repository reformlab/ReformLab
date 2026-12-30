import zipfile,io,json
z=zipfile.ZipFile("/root/.reformlab/validation/ine_epf_2019.zip"); i=zipfile.ZipFile(io.BytesIO(z.read("EPFhogar_2019.zip")))
s=i.read("SAS/EPFhogar_2019_conFormato.sas").decode("latin-1")
import re
for v in ("REGTEN","TIPOEDIF","FUENCALE","CALEF","TAMAMU","CCAA","ANNOCON","SITUREDSP","DENSIDAD","ZONARES","TIPOCASA"):
    for m in re.finditer(r"value\s+\$?\s*T?_?"+v+r"\w*\s(.*?);",s,re.S|re.I):
        print(v,re.sub(r"\s+"," ",m.group(1))[:700]); break
    else: 
        k=s.find(v); print(v,"??",s[k-100:k+200].replace("\n"," ")[:300])
