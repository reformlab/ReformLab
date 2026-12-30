import sys; sys.path.insert(0,"/tmp/claude-0/s/165121685739/scratchpad/synthetic/src")
from judge_fr import *
H={k:v for k,v in CO2.items() if k in("energy_heating_fuel","energy_natural_gas")}
R=load(REFP); ofce=np.array([96.1,123.3,138.4,151.8,167.9,191.8,194.8,205.5,241.4,250.3])
print("OFCE S12".ljust(12),ofce,"mean",ofce.mean().round(1))
for n in ("REF","A","A_rich","A_poor","A_census","A_25k","A_400k"):
    d=R if n=="REF" else load(S+f"out/{n}.parquet"); x=tenth_tax(d); h=tax(d,H); hh=by_tenth(d,lambda m:np.average(h[m],weights=d["w"][m]))
    print(n.ljust(12),x.round(1),"heating only",hh.round(0),"corr heating tax, living",round(np.corrcoef(h,np.log(np.maximum(d["income"]/d["consumption_units"],1)))[0,1],3))
