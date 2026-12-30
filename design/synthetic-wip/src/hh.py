import pyarrow.parquet as pq,numpy as np,json
t=pq.read_table("/tmp/claude-0/s/165121685739/scratchpad/hh2019b/data.parquet")
w=t["household_weight"].to_numpy(); print(w.sum(),w.min(),w.max())
for c in ("persons","cars","tenure","age_band","commune_density","dwelling","heating","surface_band","income_decile"):
    v=np.array(t[c].to_pylist()).astype(str); u,i=np.unique(v,return_inverse=True); s=np.bincount(i,w)/w.sum(); print(c,{a:round(float(b)*100,2) for a,b in zip(u,s)})
for c in ("income","consumption_units","energy_transport_fuel","energy_transport_diesel","energy_natural_gas","energy_heating_fuel"):
    v=t[c].to_numpy(); print(c,"total",(v*w).sum(),"mean",(v*w).sum()/w.sum())
s=json.load(open("/tmp/claude-0/s/165121685739/scratchpad/hh2019b/sensitivity.json")); print(json.dumps(s)[:600])
