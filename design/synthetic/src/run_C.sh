ulimit -v 4000000; cd WORK/synthetic; PY="venv/bin/python -I"
O='"order":["none","electricity","wood or other","oil or bottled gas","gas"]'
$PY src/run.py C out/C.parquet | tail -1
$PY src/run.py C out/C2.parquet '{"description":"description2.json"}' | tail -1
for s in 1 -1; do n=$([ $s = 1 ] && echo rich || echo poor); $PY src/run.py C out/C_$n.parquet "{\"change\":{\"heating\":{\"link\":{\"to\":\"living\",\"strength\":$s,$O}}}}" | tail -1; done
