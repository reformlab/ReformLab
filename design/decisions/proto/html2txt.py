import sys,re,html
t=open(sys.argv[1],encoding="utf-8",errors="replace").read()
t=re.sub(r"(?s)<(script|style|noscript|svg).*?</\1>","",t); t=re.sub(r"(?i)</(p|div|li|tr|h\d|td|th|section|br)>|<br/?>","\n",t); t=html.unescape(re.sub(r"<[^>]+>"," ",t))
print(re.sub(r"\n\s*\n+","\n",re.sub(r"[ \t\xa0]+"," ",t)))
