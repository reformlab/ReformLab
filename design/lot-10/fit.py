import sys; sys.path.insert(0, sys.argv[1])
from cheque import *
h = group(homes(sys.argv[2]), F)
size5 = h["persons"].clip(max=5); code = h["type"]*1000+h["age"]*100+h["tenure"]*10+size5
kinds,row = np.unique(code, return_inverse=True); n = np.bincount(row,h["homes"]); per = np.bincount(row,h["homes"]*h["persons"])/n
keys = {"type": kinds//1000, "age": kinds//100%10, "tenure": kinds//10%10, "size": kinds%10}
np.set_printoptions(linewidth=170, precision=1, suppress=True)
for kind in ("DEC","DISP"):
  t = deciles(sys.argv[3], kind)
  for rounds in (100, 1000):
    w,e = rake(keys,n,per,t,("type","age","tenure","size"),rounds); print(kind,rounds,"worst",round(e,4))
  w = w*per[:,None]
  for (f,k),nine in t.items() if False else [x for x in t.items() if x[0]!="all"]:
    m = w[keys[f]==k].sum(0); c = np.r_[0,np.cumsum(m)/m.sum()]
    got = np.interp(nine, EDGES, c)*100
    if abs(got-np.arange(10,100,10)).max()>1: print(kind,f,k,got)
