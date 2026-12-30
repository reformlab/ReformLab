import zipfile,io,pyarrow.parquet as pq
z=zipfile.ZipFile("/root/.reformlab/validation/ine_epf_2019.zip")
i=zipfile.ZipFile(io.BytesIO(z.read("EPFhogar_2019.zip")))
print(i.namelist())
p=[n for n in i.namelist() if n.endswith("hogar_2019.parquet")][0]
t=pq.read_table(io.BytesIO(i.read(p))); print(t.num_rows,t.column_names); print(t.slice(0,2).to_pylist())
for n in i.namelist():
    if n.endswith("xlsx"): open("/tmp/claude-0/s/165121685739/scratchpad/synthetic/dl/epf_layout.xlsx","wb").write(i.read(n))
