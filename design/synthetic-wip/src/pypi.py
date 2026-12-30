import json,glob,os
for f in sorted(glob.glob("/tmp/claude-0/s/165121685739/scratchpad/synthetic/dl/pypi/*.json")):
    try: d=json.load(open(f)); i=d["info"]
    except Exception as e: print(os.path.basename(f),"none"); continue
    u=d["urls"]; dep=[x.split(";")[0].strip() for x in (i.get("requires_dist") or []) if "extra ==" not in x]
    lic=i.get("license_expression") or (i.get("license") or "")[:60].replace("\n"," ") or [c for c in i["classifiers"] if "License" in c]
    print(os.path.basename(f)[:-5],"|",i["version"],"|",u[0]["upload_time"][:10] if u else None,"|",lic,"| py",i.get("requires_python"),"|",max([x["size"] for x in u] or [0])//1024,"KB |",len(dep),dep[:14],"|",(i["summary"] or "")[:100],"|",(i.get("project_urls") or {}).get("Homepage") or i.get("home_page"))
