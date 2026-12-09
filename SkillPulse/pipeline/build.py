"""Build the quarterly JSON feed. Run with --input to refresh from a local snapshot."""
import argparse
import json
import math
from pathlib import Path
from collections import defaultdict
from datetime import date

ROOT = Path(__file__).resolve().parents[1]
STATES = {"Maharashtra": ["Pune", "Nashik", "Nagpur"], "Karnataka": ["Bengaluru Urban", "Mysuru", "Belagavi"], "Tamil Nadu": ["Chennai", "Coimbatore", "Madurai"]}
TRADES = {"Automotive": ["EV service technician", "Automotive fitter"], "IT & ITeS": ["Software developer", "Data entry operator"], "Healthcare": ["General duty assistant", "Medical lab technician"], "Electronics": ["Electronics technician", "Assembly operator"]}
SOURCES = ["portal", "ncs", "industry"]
WEIGHTS = [.45, .25, .30]


def quarter_add(q, offset):
    y, n = map(int, q.split("-Q"))
    i = y * 4 + n - 1 + offset
    return f"{i // 4}-Q{i % 4 + 1}"


def seed():
    rows = []
    for s, (state, districts) in enumerate(STATES.items()):
        for d, district in enumerate(districts):
            for t, (sector, trades) in enumerate(TRADES.items()):
                for k, trade in enumerate(trades):
                    idx = t * 2 + k
                    base = round((651 + ((s*3+d+3)*(idx+2)*31)%853) * [1.14, .90, 1.02][d])
                    growth = [.062, .022, .051, -.012, .049, .034, .045, .006][idx]
                    sk = [.81, 1.01, .89, 1.29, .83, .98, .94, 1.22][idx] * (1 + (d-1)*.045 + (s-1)*.025)
                    for i in range(8):
                        mod = [1, 1.048, .998, 1.062, 1.018, 1.08, 1.023, 1.10][i]
                        factors = [1+growth*i,1+growth*i*.97,1+growth*i*1.09]
                        counts = [round(base * size * f * mod) for size, f in zip([1.52, .81, .53], factors)]
                        rows.append(dict(state=state, district=district, sector=sector, trade=trade, quarter=quarter_add("2024-Q4", i), portal=counts[0], ncs=counts[1], industry=counts[2], reference_openings=base, registered_workers=round(base*(2.5+.07*i+.02*d)), annual_capacity=round(4*base*sk*(1.12+.035*((i+3)//4)-.04*d)), annual_seats=round(4*base*sk*(1+.045*((i+3)//4)) / 4)*4, quarter_share=[.255,.24,.249,.256][i%4]))
    return {"provenance":"Synthetic pilot", "as_of":"2026-09-30","observations": rows}


def build(src):
    groups = defaultdict(list)
    for r in src["observations"]:
        key = tuple(r[x] for x in ("state","district","sector","trade"))
        if any(not isinstance(v,str) or not v.strip() for v in key):
            raise ValueError("Missing geography or trade")
        for x in SOURCES + ["reference_openings","annual_seats","quarter_share"] + [x for x in ("registered_workers","annual_capacity") if x in r]:
            if type(r[x]) not in (int,float) or not math.isfinite(r[x]) or r[x] < 0:
                raise ValueError("Invalid " + x)
        if r["quarter_share"] > 1 or quarter_add(r["quarter"],0) != r["quarter"]:
            raise ValueError("Invalid allocation or quarter")
        groups[key].append(r)
    if not groups:
        raise ValueError("Empty snapshot")
    calendars = set()
    records = []
    for key, series in groups.items():
        series.sort(key=lambda r:r["quarter"])
        base = series[0]
        quarters = [r["quarter"] for r in series]
        if len(series) < 4 or quarters != [quarter_add(quarters[0],i) for i in range(len(series))]:
            raise ValueError("Each trade requires consecutive unique quarters")
        if not all(base[x] > 0 for x in SOURCES) or base["reference_openings"] <= 0:
            raise ValueError("Missing positive base-quarter calibration")
        calendars.add(tuple(quarters))
        points = []
        for r in series:
            index = sum(w*r[x]/base[x] for w,x in zip(WEIGHTS,SOURCES))
            allocated = round(r["annual_seats"]*r["quarter_share"])
            installed = round(r["annual_capacity"]*r["quarter_share"]) if "annual_capacity" in r else None
            effective = min(allocated, installed) if installed is not None else allocated
            points.append(dict(quarter=r["quarter"], demand=round(base["reference_openings"]*index), capacity=effective, allocated_seats=allocated, annual_allocated_seats=r["annual_seats"], annual_capacity=r.get("annual_capacity"), registered_workers=r.get("registered_workers"), index=round(index*100,2), forecast=False))
        slope = (points[-1]["demand"] - points[-4]["demand"])/3
        anchor = points[-1]
        for h in range(1,4):
            demand = max(0,round(anchor["demand"] + h*slope))
            points.append(dict(**{k:anchor[k] for k in ("capacity","allocated_seats","annual_allocated_seats","annual_capacity")},registered_workers=None,quarter=quarter_add(quarters[-1],h),demand=demand,index=round(100*demand/base["reference_openings"],2),forecast=True))
        for p in points:
            p["gap"]=p["demand"]-p["capacity"]
            p["gap_rate"]=round(p["gap"]/p["capacity"],5) if p["capacity"] else None
            p["status"]=("acute" if p["demand"] else "balanced") if p["capacity"]==0 else ("acute" if p["gap_rate"]>=.25 else "shortage" if p["gap_rate"]>=.10 else "surplus" if p["gap_rate"]<=-.10 else "balanced")
        records.append(dict(zip(("state","district","sector","trade"),key),series=points))
    if len(calendars)!=1:
        raise ValueError("Align quarter coverage across the snapshot")
    date.fromisoformat(src["as_of"])
    return dict(version=1,as_of=src["as_of"],provenance=src["provenance"],last_observed=quarters[-1],records=records)

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--input",type=Path,help="Normalised quarterly observations JSON")
    args=ap.parse_args()
    src=json.loads(args.input.read_text()) if args.input else seed()
    feed=build(src)
    out=ROOT/"dist"/"api"
    out.mkdir(exist_ok=True)
    for name,data in [("forecasts",feed),("observations",src)]:
        path=out/(name+".json")
        tmp=path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data,ensure_ascii=False,separators=(",",":")))
        tmp.replace(path)
