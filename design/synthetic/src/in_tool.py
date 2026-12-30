# runs the engine of the repository on a population of the prototype
import sys; sys.path.insert(0,"/home/user/ReformLab/src")
from pathlib import Path; import numpy as np, pyarrow.parquet as pq, time, tempfile
from reformlab.population.table import read_table
from reformlab.computation.types import PopulationData
from reformlab.interfaces.api import run_scenario, create_adapter
O=Path("WORK/synthetic/out")
for n in sys.argv[1:]:
    t=time.time(); h=read_table(O/f"{n}.parquet"); print(n,"accepted by the tool:",h.households.num_rows,"rows,",[str(w)[:110] for w in h.warnings][:3])
    r=run_scenario({"template_name":"carbon-tax-flat-no-redistribution","policy":{"rate_schedule":{2019:44.6},"covered_categories":["transport_fuel","heating_fuel","natural_gas"]},"start_year":2019,"end_year":2019,"population_path":O/f"{n}.parquet"},adapter=create_adapter())
    p=r.panel_output.table.sort_by("household_id"); x=np.asarray(p["carbon_tax"].to_numpy()); w=h.households["household_weight"].to_numpy(); d=h.households["income_decile"].to_numpy()
    print("  tax by tenth",(np.bincount(d,x*w)[1:]/np.bincount(d,w)[1:]).round(1),"total Md",round((x*w).sum()/1e9,3),"seconds",round(time.time()-t,1))
