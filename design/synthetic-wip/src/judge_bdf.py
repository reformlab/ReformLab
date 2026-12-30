import sys; sys.path.insert(0,"/tmp/claude-0/s/165121685739/scratchpad/synthetic/src")
from judge_fr import *
import csv
b={}
for r in csv.DictReader(open(S+"dl/bdf_csv/tm106.csv"),delimiter=";"):
    if r["DECUC"]!="TOT": b.setdefault(r["NOMENCLATURE"],{})[int(r["DECUC"])]=float(r["CONSO"])
g,o,m=(np.array([b[c][k] for k in range(1,11)]) for c in("0452","0453","0722"))
q=lambda d,c:by_tenth(d,lambda s:np.average(d[c][s],weights=d["w"][s]))
A,R=load(S+"out/A.parquet"),load(REFP)
for n,x,c in(("gas",g,"energy_natural_gas"),("oil",o,"energy_heating_fuel")):
    print(n,"BDF17",(x/x.mean()).round(2),"A",(q(A,c)/q(A,c).mean()).round(2),"REF",(q(R,c)/q(R,c).mean()).round(2))
    a=q(A,c)/q(A,c).mean(); print("   worst gap",abs(a/(x/x.mean())-1).max().round(2),"D10/D1",(x[9]/x[0]).round(2),(a[9]/a[0]).round(2))
mf=lambda d:q(d,"energy_transport_fuel")*1.507+q(d,"energy_transport_diesel")*1.44
print("motor",(m/m.mean()).round(2),(mf(A)/mf(A).mean()).round(2),"EUR",m.mean(),mf(A).mean().round())
# what if gas and oil follow BDF17 by tenth, at the same national totals
f=lambda d:q(d,"energy_transport_fuel")*2.32+q(d,"energy_transport_diesel")*2.62
new=(f(A)+q(A,"energy_natural_gas").mean()*g/g.mean()*2.086+q(A,"energy_heating_fuel").mean()*o/o.mean()*2.65)*RATE/1000
print("tax with BDF17 profile",new.round(0),"A",tenth_tax(A).round(0),"gap %",((tenth_tax(A)/new-1)*100).round(1))
