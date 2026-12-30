import json
S="/tmp/claude-0/s/165121685739/scratchpad/synthetic/"
d={"id":"fr-rich-2019","title":"French households with home, label, cars, spending and wealth, from open files","start":{"file":"homes.parquet","weight":"weight","rows":300000,"sorted_by":["department","tenure","dwelling","household_type","persons","age","heating"]},
"steps":[
 {"band":"size","of":"persons","bounds":[1,2,3,4,5],"classes":[1,2,3,4,5]},
 {"band":"age_group","of":"age","bounds":[0,30,40,50,60,75],"classes":["under 30","30 to 39","40 to 49","50 to 59","60 to 74","75 or more"]},
 {"add":"living","separately_by":"department","tables":["living_all.csv","living_age.csv","living_size.csv","living_tenure.csv"],"counted":"people","shape":"logistic"},
 {"rank":"income_decile","of":"living","into":10},
 {"amount":"income","multiply":["living","consumption_units"]},
 {"add":"building_year","tables":["year_all.csv","year_period.csv"]},
 {"band":"built","of":"building_year","bounds":[0,1948,1975,1989,2001,2006,2013],"classes":["before 1948","1948 to 1974","1975 to 1988","1989 to 2000","2001 to 2005","2006 to 2012","2013 to 2022"]},
 {"band":"surface_label","of":"surface_band","classes":{"under 30":["under 30 m2"],"30 to 59":["30 to 39 m2","40 to 59 m2"],"60 to 99":["60 to 79 m2","80 to 99 m2"],"100 or more":["100 to 119 m2","120 m2 or more"]}},
 {"band":"energy_label","of":"heating","classes":{"electricity":["electricity"],"gas":["gas"],"oil":["oil"],"wood or district":["wood or other","district"]}},
 {"add":"label","tables":["label_dwelling.csv","label_surface.csv","label_built.csv","label_energy.csv","label_region.csv","label_tenure.csv"]},
 {"band":"age_band","of":"age","bounds":[0,40,65],"classes":["under 40","40 to 64","65 or more"]},
 {"band":"paris","of":"department","classes":{"1":["75","77","78","91","92","93","94","95"],"0":None}},
 {"match":"donors.parquet","when":{"cars":{"min":1}},"keys":["cars","income_decile","age_band","size","paris"],"copy":["energy_transport_fuel","energy_transport_diesel","main_car_energy","survey_household"],"at_least":5,"weight":"weight"},
 {"amount":"surface","means":["surface.csv"]},
 {"amount":"energy_natural_gas","when":{"heating":"gas"},"multiply":["surface"],"total":12802438707.6},
 {"amount":"energy_heating_fuel","when":{"heating":"oil"},"multiply":["surface"],"total":5869625597.3},
 {"band":"household_type5","of":"household_type","classes":{"alone":["man alone","woman alone"],"one parent":["one parent"],"couple":["couple"],"couple with children":["couple with children"],"other":["other"]}},
 {"amount":"spending","means":["spending_type.csv","spending_tenth.csv"]},
 {"band":"age_wealth","of":"age","bounds":[0,30,40,50,60,70],"classes":["under 30","30 to 39","40 to 49","50 to 59","60 to 69","70 or more"]},
 {"rank":"income_quarter","of":"income","into":4},
 {"amount":"owned_surface","when":{"tenure":"owner"},"multiply":["surface"]},
 {"add":"wealth","tables":["wealth_all.csv","wealth_age.csv","wealth_income.csv"],"shape":"logistic"},
 {"mix":"energy_spending","of":{"energy_transport_fuel":1.507,"energy_transport_diesel":1.44,"energy_heating_fuel":0.931,"energy_natural_gas":0.8086}},
 {"mix":"energy_share","of":{"energy_spending":1},"per":"income"}],
"rules":[
 {"name":"no car, no motor fuel","when":{"cars":0},"must":{"energy_transport_fuel":0,"energy_transport_diesel":0}},
 {"name":"gas burns only where the home is heated with gas","when":{"heating":["oil","electricity","district","wood or other"]},"must":{"energy_natural_gas":0}},
 {"name":"oil burns only where the home is heated with oil","when":{"heating":["gas","electricity","district","wood or other"]},"must":{"energy_heating_fuel":0}},
 {"name":"a tenant owns no part of the home","when":{"tenure":["social tenant","private tenant"]},"must":{"owned_surface":0}},
 {"name":"a person alone is one person","when":{"household_type":["man alone","woman alone"]},"must":{"persons":1}},
 {"name":"a couple is two persons or more","when":{"household_type":["couple","couple with children","one parent"]},"must":{"persons":{"min":2}}},
 {"name":"consumption units between 1 and the number of persons","must":{"consumption_units":{"min":1,"max":"people"}}},
 {"name":"a home built since 2013 is not labelled F or G","when":{"built":"2013 to 2022"},"must":{"label":["A","B","C","D","E"]},"tolerated":0.1,"why":"800 homes of this kind among 3.2 million in the published table"},
 {"name":"an owner has a wealth of 30,000 EUR or more","when":{"tenure":"owner"},"must":{"wealth":{"min":30000}}},
 {"name":"a living standard above 1,000 EUR a year","must":{"living":{"min":1000}},"tolerated":0.5,"why":"Filosofi counts incomes near zero, or below"},
 {"name":"energy costs less than half of the income","must":{"energy_share":{"max":0.5}},"tolerated":0.5,"why":"very low incomes of one year are common in tax data"}]}
import csv
deps=sorted({r["department"] for r in csv.DictReader(open(S+"B/living_all.csv"))})
for s in d["steps"]:
    if s.get("band")=="paris": s["classes"]={"1":s["classes"]["1"],"0":[x for x in deps if x not in s["classes"]["1"]]}
json.dump(d,open(S+"B/description.json","w"),indent=1,ensure_ascii=False)

import copy; e=copy.deepcopy(d); e["id"]="fr-rich-2019-second"; new=[]
for s in e["steps"]:
    n=next(iter(s.values()))
    if n=="living": s["tables"]=["living_all.csv","living_age.csv","living_size.csv","living_tenure.csv","living_type.csv"]; s["link"]={"to":"cars","strength":0.3}
    if n=="label": s["tables"].insert(5,"label_quintile.csv")
    if n=="wealth": s["tables"].insert(1,"wealth_occupation.csv"); s["partial"]=["wealth_occupation.csv"]
    if n=="spending": s["means"]=["spending_type.csv","spending_age.csv","spending_tenure.csv","spending_tenth.csv"]; new+=[{"band":"owns","of":"tenure","classes":{"yes":["owner"],"no":["social tenant","private tenant"]}},{"band":"age_spending","of":"age","bounds":[0,25,35,45,55,65,75],"classes":["under 25","25 to 34","35 to 44","45 to 54","55 to 64","65 to 74","75 or more"]}]
    new.append(s)
    if n=="income_decile": new.append({"rank":"quintile","of":"living","into":5})
e["steps"]=new; json.dump(e,open(S+"B/description2.json","w"),indent=1,ensure_ascii=False)
