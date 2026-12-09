"""Convert de-identified quarterly source extracts into the forecast builder's schema."""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
from build import build

GROUP = ("state", "district", "sector", "trade", "quarter")


def read(directory, name):
    with (directory / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def unique_map(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"Duplicate key {k}")
        out[k] = v
    return out


def normalise(directory):
    meta = json.loads((directory / "metadata.json").read_text())
    codes = unique_map(((r["scheme"], r["code"]), (r["sector"], r["trade"])) for r in read(directory, "crosswalk"))
    places = unique_map((r["district_code"], (r["state"], r["district"])) for r in read(directory, "districts"))

    def key(r):
        return (*places[r["district_code"]], *codes[r["scheme"],r["code"]], r["quarter"])

    # Employers must supply a common vacancy identity across channels.
    # Keep reposts in their first quarter, with NCS precedence within that quarter.
    postings = sorted(read(directory,"vacancies"), key=lambda r:(r["quarter"],r["channel"]!="ncs"))
    seen = {}
    counts = defaultdict(lambda:dict(portal=0, ncs=0, industry=0))
    for r in postings:
        k = key(r)
        n = int(r["openings"])
        if not r["vacancy_id"].strip() or r["channel"] not in ("portal","ncs") or n < 0:
            raise ValueError("Invalid vacancy row")
        if r["vacancy_id"] in seen:
            if seen[r["vacancy_id"]] != (k[:4], n):
                raise ValueError("Conflicting duplicate vacancy")
            continue
        seen[r["vacancy_id"]] = (k[:4], n)
        counts[k][r["channel"]] += n
    plans=unique_map((r["plan_id"],r) for r in read(directory,"industry"))
    for plan,r in plans.items():
        n=int(r["planned_hires"])
        if not plan.strip() or n < 0:
            raise ValueError("Invalid hiring plan")
        counts[key(r)]["industry"] += n
    ref=unique_map(((*places[r["district_code"]],*codes[r["scheme"],r["code"]]),float(r["reference_openings"])) for r in read(directory,"reference"))
    allocations=defaultdict(lambda:[0,0.0,0,True])
    seats=unique_map(((r["centre_id"],key(r)),r) for r in read(directory,"seats"))
    for (centre,k),r in seats.items():
        annual=int(r["annual_seats"])
        share=float(r["quarter_share"])
        if not centre.strip() or annual<0 or not 0<=share<=1:
            raise ValueError("Invalid centre allocation")
        allocations[k][0]+=annual
        allocations[k][1]+=annual*share
        if r.get("annual_capacity","") != "":
            capacity=int(r["annual_capacity"])
            if capacity < 0:
                raise ValueError("Invalid annual centre capacity")
            allocations[k][2]+=capacity
        else:
            allocations[k][3]=False
    if set(counts)-set(allocations):
        raise ValueError("Missing allocation row. Supply an explicit zero when appropriate.")
    observations=[]
    registered = {}
    if (directory / "workers.csv").exists():
        registered=unique_map((key(r),int(r["registered_workers"])) for r in read(directory,"workers"))
        if set(registered)-set(allocations) or any(v<0 for v in registered.values()):
            raise ValueError("Invalid worker context row")
    for k,(annual,quarterly,capacity,has_capacity) in allocations.items():
        observations.append({**dict(zip(GROUP,k)),**counts[k],**({"annual_capacity":capacity} if has_capacity else {}),**({"registered_workers":registered[k]} if k in registered else {}),"reference_openings":ref[k[:4]],"annual_seats":annual,"quarter_share":quarterly/annual if annual else 0})
    result={"as_of":meta["as_of"],"provenance":meta["provenance"],"observations":observations}
    build(result)
    return result

if __name__=="__main__":
    if len(sys.argv)!=3:
        raise SystemExit("Usage: python pipeline/normalise.py INPUT_DIRECTORY OUTPUT_JSON")
    src=normalise(Path(sys.argv[1]))
    Path(sys.argv[2]).write_text(json.dumps(src,ensure_ascii=False))
