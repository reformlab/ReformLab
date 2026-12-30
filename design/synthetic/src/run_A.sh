ulimit -v 4000000; cd WORK/synthetic; PY="venv/bin/python -I"
O='"order":["wood or other","district","electricity","gas","oil"]'
$PY src/run.py A out/A.parquet | tail -1
$PY src/run.py A out/A_census.parquet '{"change":{"heating":{"tables":["surface_band_heating.csv","tenure_heating.csv","dwelling_heating.csv"]}}}' | tail -1
$PY src/run.py A out/A_rich.parquet "{\"change\":{\"heating\":{\"link\":{\"to\":\"living\",\"strength\":1,$O}}}}" | tail -1
$PY src/run.py A out/A_poor.parquet "{\"change\":{\"heating\":{\"link\":{\"to\":\"living\",\"strength\":-1,$O}}}}" | tail -1
$PY src/run.py A out/A_25k.parquet '{"rows":25000}' | tail -1
$PY src/run.py A out/A_400k.parquet '{"rows":400000}' | tail -1
