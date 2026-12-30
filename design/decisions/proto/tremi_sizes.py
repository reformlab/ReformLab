# Only sample sizes, no result: how many heating replacements by tenure in Tremi 2020
import sys,pandas as pd,warnings; warnings.filterwarnings("ignore")
d=pd.read_csv(sys.argv[1],sep=";",low_memory=False)
q1=[c for c in d if c.startswith("Q1_")]
g=(d[q1].apply(pd.to_numeric,errors="coerce")==51).any(axis=1)
m=g&(d.Recode_Court_Long==1)
print("rows",len(d),"weights",d.wCal.sum() if d.wCal.dtype!=object else d.wCal.str.replace(",",".").astype(float).sum())
print("heating replaced, long form, by tenure (count of answers):"); print(d[m].groupby("Q100").size())
print("  of which finished in 2019:"); print(d[m&(d.Q6_51==3)].groupby("Q100").size())
print("all by tenure"); print(d.groupby("Q100",dropna=False).size())
print([c for c in d.columns if c.startswith(("Q2_","Q71","Q74","Q3_","Q51","Q73","Q72","Q70","Q75"))][:80])
print(len(d.columns)); print(list(d.columns)[:60]); print(list(d.columns)[-120:])
