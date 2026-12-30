import pyarrow.parquet as pq
f=pq.ParquetFile("/tmp/claude-0/s/165121685739/scratchpad/lot9/data/rp2020/fd-indcvi-2020.parquet")
print(f.metadata.num_rows,f.metadata.num_row_groups); print(f.schema_arrow.names)
t=f.read_row_group(0); print(t.slice(0,3).to_pylist()[0])
h=pq.read_table("/tmp/claude-0/s/165121685739/scratchpad/lot10wt/data/populations/fr-types-2019/homes_2020.parquet"); print(h.schema, h.num_rows)
b=pq.read_table("/tmp/claude-0/s/165121685739/scratchpad/hh2019b/data.parquet"); print(b.schema)
