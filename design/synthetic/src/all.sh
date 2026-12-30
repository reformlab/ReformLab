# builds and judges everything, in order
ulimit -v 4000000; cd WORK/synthetic; PY="venv/bin/python -I"
bash src/run_A.sh; $PY src/judge_A.py > out/judge_A.txt; $PY src/judge_bounds.py > out/judge_bounds.txt
bash src/run_C.sh; $PY src/judge_C.py > out/judge_C.txt; $PY src/judge_C.py 2 > out/judge_C2.txt; bash src/strength_es.sh > out/strength_es.txt
bash src/range_A.sh > out/range_A.txt
$PY src/run.py B out/B.parquet | tail -1; $PY src/judge_B.py B > out/judge_B.txt
$PY src/run.py B out/B2.parquet '{"description":"description2.json","strength":0.3}' | tail -1; $PY src/judge_B2.py B2 > out/judge_B2.txt; $PY src/judge_B.py B2 > out/judge_B2_given.txt
cp out/B2.parquet out/again.parquet; $PY src/run.py B out/again.parquet '{"description":"description2.json","strength":0.3}' | tail -1; cmp out/B2.parquet out/again.parquet && echo identical; rm out/again.parquet*
