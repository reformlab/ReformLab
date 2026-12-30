import sys; sys.path.insert(0,"/tmp/claude-0/s/165121685739/scratchpad/synthetic/src")
from judge_fr import *; import csv
t={}
for r in csv.DictReader(open(S+"A/tenth_cars.csv")): t[(str(int(float(r["income_decile"]))),str(int(float(r["cars"]))))]=float(r["share"])/1000
z=sum(t.values()); t={k:v/z for k,v in t.items()}
pub=np.array([.6874,.8767,1.032,1.1878,1.2534,1.3685,1.4751,1.4538,1.5452,1.4523])
for x in sys.argv[1:]:
    B=load(S+f"out/s{x}.parquet"); c=np.array([0,1,2,3.259])[B["cars"]]; o=by_tenth(B,lambda m:c[m].mean()); print("strength",x,"to move",round(move(cross(B,("income_decile","cars")),t),2),"cars gap %",((o/pub-1)*100).round(0))
