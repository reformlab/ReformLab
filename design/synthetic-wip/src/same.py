import sys; sys.path.insert(0,"/tmp/claude-0/s/165121685739/scratchpad/synthetic/src")
from judge_fr import *
a,b=load(sys.argv[1]),load(sys.argv[2]); print("tax",(tenth_tax(a)-tenth_tax(b)).round(2)); print("rows that change",{c:f"{np.mean(a[c]!=b[c]):.4%}" for c in a if a[c].dtype.kind in "Ui" and c in b}, "living, largest relative change",np.abs(a["living"]/b["living"]-1).max().round(5))
