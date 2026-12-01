import re, csv, sys, time, html, urllib.request
SET = sys.argv[1]; OUT = sys.argv[2]
row_re = re.compile(r'<tr class="[^"]*" id="(\d+)">(.*?)</tr>', re.S)
def fetch(p):
    url = f"https://deckbox.org/sets/{SET}?o=d&s=i&p={p}"
    req = urllib.request.Request(url, headers={"User-Agent": "commander-builder/0.1"})
    for i in range(4):
        try: return urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
        except Exception as e: time.sleep(3*(i+1))
    raise SystemExit(f"fail page {p}")
first = fetch(1)
pages = max(int(x) for x in re.findall(r'p=(\d+)', first))
rows = []
for p in range(1, pages+1):
    page = first if p == 1 else fetch(p)
    for rid, body in row_re.findall(page):
        cnt = re.search(r'inventory_count[^>]*>(\d+)<', body)
        name = re.search(r"href='https://deckbox.org/mtg/[^']*'[^>]*>([^<]+)</a>", body)
        if not (cnt and name): continue
        ed = re.search(r'esym_svg\'><svg class=\'esym_(\w+)[^\']*\' data-title="([^"]*?)(?: \(Card #([^)]*)\))?"', body)
        foil = 'data-title="Foil"' in body
        lang = re.search(r"class='flag [^']*' data-title='([^']*)'", body)
        typ = re.search(r'max_15rem">([^<]*)<', body)
        rows.append([int(cnt.group(1)), html.unescape(name.group(1)),
            html.unescape(ed.group(2)) if ed else "", ed.group(1) if ed else "", (ed.group(3) or "") if ed else "",
            "foil" if foil else "", lang.group(1) if lang else "English", html.unescape(typ.group(1)) if typ else ""])
    print(p, len(rows), flush=True)
    time.sleep(1.2)
with open(OUT, "w", newline="") as f:
    w = csv.writer(f); w.writerow(["Count","Name","Edition","Edition Code","Card Number","Foil","Language","Type"]); w.writerows(rows)
print("done", len(rows), sum(r[0] for r in rows))
