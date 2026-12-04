#!/usr/bin/env python3
# Control only (Lucas, 2026-12-04): compares a build with what EDHREC plays for that commander, to find cards the
# rules don't understand. Usage: UNDERDECK_COLLECTION=coleccion.csv python tools/edhrec_audit.py "Tasigur, the Golden Fang" 4
# It never feeds the app's choices.
"""Diagnostic only: what EDHREC (bracket 4 page) plays with a commander that Lucas owns, vs what Underdeck picked."""
import sys, json, re, urllib.request, os
import os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from commander_builder.api import AppState
from commander_builder.engine import Engine, roles_of
from commander_builder.collection import Collection
from commander_builder.explain import why_not
from commander_builder import combos
combos.load_offline(os.environ["UNDERDECK_COMBOS"]) if os.environ.get("UNDERDECK_COMBOS") else None
st=AppState(); st.load_db(); db=st.db
col=Collection(db); col.add_file(os.environ["UNDERDECK_COLLECTION"])
e=Engine(db,col,log=lambda m:None)
cmd=sys.argv[1]; b=int(sys.argv[2])
slug=re.sub(r"[^a-z0-9]+","-",cmd.lower().replace("'","")).strip("-")
suffix={3:"upgraded",4:"optimized",5:"cedh"}[b]
def get(u):
    try: return json.load(urllib.request.urlopen(u, timeout=30))
    except Exception as ex: return None
d=get(f"https://json.edhrec.com/pages/commanders/{slug}/{suffix}.json") or get(f"https://json.edhrec.com/pages/commanders/{slug}.json")
rate={}
for cl in d['container']['json_dict']['cardlists']:
    for v in cl['cardviews']:
        if v.get('potential_decks'): rate[v['name']]=v['num_decks']/v['potential_decks']
r=e.build(cmd,b,with_upgrades=False)
P={p.card.name for p in r.picks}
owned=[n for n in rate if col.owns(n) and db.get(n)]
miss=sorted([n for n in owned if n not in P and not db.get(n).is_land], key=lambda n:-rate[n])
print(cmd,"B",b,"edhrec cards owned:",len(owned),"in deck:",sum(n in P for n in owned))
for n in miss[:25]:
    sc=r.scored.get(n)
    print(f"  {rate[n]:.0%} {n:32s}", sc and (round(sc.score,1), sc.reasons), "|", " ".join(why_not(n,r,e)["lines"])[:160])
weak=sorted((p for p in r.picks if not p.card.is_land and p.forced_by!='combo'), key=lambda p:p.score)[:12]
print("weakest picks:", [(p.card.name, round(p.score,1), p.forced_by) for p in weak])
syn=sorted((p for p in r.picks if p.forced_by=='sinergia'), key=lambda p:p.score)
print("SYN picks:", [(p.card.name, round(p.score,1), round(p.synergy,1), round(p.card.tags['power'],1)) for p in syn])
print("counts", r.role_counts, r.targets)
