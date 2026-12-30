import re,html,sys
t=open(sys.argv[1],encoding="utf8",errors="replace").read()
t=re.sub(r"(?s)<(script|style|svg).*?</\1>","",t)
t=re.sub(r"</(p|h\d|li|tr|div)>","\n",t)
t=html.unescape(re.sub(r"<[^>]+>"," ",t));t=re.sub(r"[ \t]+"," ",t);t=re.sub(r"\n\s*\n+","\n",t)
print(t)
