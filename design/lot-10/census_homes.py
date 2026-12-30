"""Prototype, step 1: homes of the census of 2020 by type, with their tax households. Writes homes.parquet."""
import sys
import numpy as np, pyarrow as pa, pyarrow.compute as pc, pyarrow.parquet as pq

src, out = sys.argv[1:3]

def codes(name):
    c = pq.read_table(src, columns=[name])[name]
    return c.cast(pa.string()) if pa.types.is_dictionary(c.type) else c
def num(name):
    c = codes(name)
    return pc.cast(pc.replace_substring_regex(c, "[A-Z]+", "9"), pa.int16()).to_numpy().astype(np.int16)

canton = codes("CANTVILLE").combine_chunks().dictionary_encode().indices.to_numpy()
d = codes("NUMMI").combine_chunks()
outside = pc.equal(d, "Z").to_numpy(zero_copy_only=False)
n = pc.cast(pc.replace_with_mask(d, pa.array(outside), "0"), pa.int64()).to_numpy()
key = canton.astype(np.int64) * 10**8 + n
home = np.cumsum(np.r_[True, (key[1:] != key[:-1]) | outside[1:]]) - 1
age = codes("AGEREV").to_numpy().astype(np.int16); weight = codes("IPONDI").to_numpy()
link, status, act, fam, sex = (num(x) for x in ("LPRF", "STAT_CONJ", "TACT", "NUMF", "SEXE"))
ref = num("LPRM") == 1
stocd, hlm, voit = num("STOCD"), num("HLML"), num("VOIT")
metro = pc.equal(codes("METRODOM"), "M").to_numpy(zero_copy_only=False)
N = home[-1] + 1
by = lambda x: np.bincount(home, x, N)
size = by(np.ones(len(home)))
student = (act == 22) & (age <= 25)
partner, child, first = link == 2, link == 3, link == 1
dependent = child & ((age <= 18) | (~np.isin(status, (1, 2)) & ((age <= 21) | (student))))
minor = age <= 18
families = by((first).astype(float))
couple = by(partner.astype(float))
# tax households: one per adult who is neither a dependent child nor the spouse of a married or PACS couple
fkey = home * 3 + np.where(np.isin(fam, (1, 2)), fam, 0)
head_status = np.zeros(3 * N, np.int8); np.maximum.at(head_status, fkey[first], np.isin(status[first], (1, 2)).astype(np.int8))
joint_partner = partner & (head_status[fkey] == 1)
foyer = ~dependent & ~joint_partner & (age >= 19)
nf = by(foyer.astype(float))
units = 1 + 0.5 * (by((age >= 14).astype(float)) - 1).clip(0) + 0.3 * by((age < 14).astype(float))
# tax household of the reference person: members of the main family, without the unmarried partner
rfam = np.zeros(N, np.int64); rfam[home[ref]] = fkey[ref]
rlink = np.zeros(N, np.int8); rlink[home[ref]] = link[ref]
main = fkey == rfam[home]
infam = np.isin(link, (1, 2, 3))
member = np.where(ref, True, main & infam & (dependent | joint_partner | (first & (head_status[fkey] == 1))) & np.isin(rlink[home], (1, 2)))
earner = (np.isin(act, (11, 12, 21)) & (age >= 19))
r = np.zeros(N, np.int64); r[home[ref]] = np.flatnonzero(ref)
has = by(ref.astype(float)) == 1
alone = size == 1
oneparent = (families == 1) & (couple == 0)
only_family = by((infam & (dependent | first | partner)).astype(float)) == size  # nobody else, no independent child
typ = np.where(alone, np.where(sex[r] == 1, 1, 2),
      np.where((families == 1) & only_family, np.where(couple == 1, np.where(size == 2, 3, 4), np.where(oneparent, 5, 6)), 6))
ten = np.where(stocd[r] == 10, 1, np.where((stocd[r] == 22) | (hlm[r] == 1), 2, np.where(np.isin(stocd[r], (21, 23)), 3, 4)))
print("STOCD", np.unique(stocd, return_counts=True), "HLML", np.unique(hlm, return_counts=True))
a = age[r]
ageb = np.digitize(a, (30, 40, 50, 60, 75)) + 1
ok = has & ~outside[r] & (np.bincount(home, outside, N) == 0)
cols = dict(metro=metro[r], type=typ, age=ageb, tenure=ten, persons=size.clip(max=8), units10=np.round(units * 10), foyers=nf.clip(max=4),
            persons_f=by(member.astype(float)).clip(max=8), earners=by(earner.astype(float)).clip(max=4), earners_f=by((earner & member).astype(float)).clip(max=2),
            student=(by((student & (link != 3)).astype(float)) == size), cars=np.where(voit[r] == 9, 0, voit[r]).clip(max=2),
            ref_age=np.digitize(a, (40, 65)))
code, base = np.zeros(int(ok.sum()), np.int64), [1000 if k == "units10" else 10 for k in cols]  # one number per home, not 13 columns: less memory
for v, m in zip(cols.values(), base): code = code * m + np.asarray(v)[ok].astype(np.int64)
keys, inv = np.unique(code, return_inverse=True); parts = []
for m in reversed(base): keys, digit = np.divmod(keys, m); parts.append(digit)
u = np.stack(parts[::-1], 1)
t = pa.table({**{k: u[:, i] for i, k in enumerate(cols)}, "homes": np.bincount(inv.ravel(), weight[r][ok])})
pq.write_table(t, out)
w = t["homes"].to_numpy()
print(t.num_rows, "homes", w.sum(), "mainland", w[u[:, 0] == 1].sum())
for i, k in enumerate(cols): print(k, {int(v): round(w[(u[:, i] == v) & (u[:, 0] == 1)].sum() / 1e3) for v in np.unique(u[:, i])})
