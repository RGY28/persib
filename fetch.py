import requests, json, sys
from datetime import datetime

# HYBRID FINAL: Klasemen dari Wikipedia via pandas (full 18 tim)
# Next match dari SportsDB (key 123, cuma 1 match, aman dari limit 5)

print("=== 1. KLASMEN DARI WIKIPEDIA VIA PANDAS ===")
table = []
try:
    import pandas as pd
    url = "https://en.wikipedia.org/wiki/2026%E2%80%9327_Super_League_(Indonesia)"
    print(f"Baca {url}")
    tables = pd.read_html(url)
    print(f"pandas dapet {len(tables)} tabel di page itu")
    for i, df in enumerate(tables):
        print(f"  Tabel {i}: shape={df.shape}, kolom={list(df.columns)[:5]}")
        # Cari tabel klasemen: yang kolomnya ada 'Team' + 'Pts' / 'Pld'
        cols = [str(c).lower() for c in df.columns]
        cols_str = " ".join(cols)
        if "team" in cols_str and ("pts" in cols_str or "points" in cols_str):
            print(f"  -> INI TABEL KLASMEN, tabel ke-{i}")
            print(df.head(20).to_string())
            # Kolomnya biasanya: Pos, Team, Pld, W, D, L, GF, GA, GD, Pts
            # Cari nama kolom yang bener
            team_col = None
            played_col = None
            pts_col = None
            for c in df.columns:
                cl = str(c).lower()
                if "team" in cl:
                    team_col = c
                if cl.strip() in ["pld", "p", "played", "mp"]:
                    played_col = c
                if cl.strip() in ["pts", "points", "pt"]:
                    pts_col = c
            print(f"  team_col={team_col}, played_col={played_col}, pts_col={pts_col}")
            if team_col is None or pts_col is None:
                continue
            for _, row in df.iterrows():
                team_raw = str(row[team_col]).strip()
                # Skip baris header / kosong / yang bukan tim
                if team_raw in ["nan", "Team", ""] or len(team_raw) < 3:
                    continue
                # Bersihin: "Persija Jakarta" kadang ada footnote "[a]" / "Persib Bandung (C)"
                team = team_raw.split("[")[0].strip()
                # Buang "(C)" "(R)" dll
                team = team.replace("(C)", "").replace("(R)", "").strip()
                try:
                    played = int(float(row[played_col])) if played_col is not None else 0
                    pts = int(float(row[pts_col]))
                except:
                    continue
                # Validasi: played 0-34, pts 0-102, biar gak keambil tabel lain
                if 0 <= played <= 34 and 0 <= pts <= 102:
                    print(f"    {team} P={played} Pts={pts}")
                    table.append({"team": team, "played": played, "points": pts})
            break

    # Hapus duplikat, urutkan
    seen = {}
    for t in table:
        if t["team"] not in seen:
            seen[t["team"]] = t
    table = list(seen.values())
    table = sorted(table, key=lambda x: x["points"], reverse=True)
    for i, row in enumerate(table):
        row["pos"] = i + 1
    print(f"TABLE FINAL: {len(table)} tim, top3: {table[:3]}")

except Exception as e:
    print(f"Gagal pandas: {e}")
    import traceback; traceback.print_exc()

if len(table) < 15:
    print(f"ERROR: Cuma dapet {len(table)} tim, butuh 18. STOP")
    sys.exit(1)

print("=== 2. NEXT MATCH DARI SPORTSDB ===")
BASE = "https://www.thesportsdb.com/api/v1/json/123"
def get(url):
    r = requests.get(url, timeout=30)
    print(f"GET {url} -> {r.status_code}")
    try:
        return r.json()
    except:
        return {}

p = get(f"{BASE}/searchteams.php?t=Persib")
persib_id = None
for tm in p.get("teams", []) or []:
    if "Persib" in (tm.get("strTeam") or ""):
        persib_id = tm.get("idTeam")
        print(f"Persib id={persib_id}")
        break
if not persib_id:
    print("ERROR: Persib gak ketemu")
    sys.exit(1)

n = get(f"{BASE}/eventsnext.php?id={persib_id}")
events = n.get("events", []) or []
if not events:
    print("ERROR: eventsnext kosong")
    sys.exit(1)
e = events[0]
print(f"  {e.get('strHomeTeam')} vs {e.get('strAwayTeam')} | {e.get('dateEvent')} {e.get('strTime')}")
next_match = {
    "home": e.get("strHomeTeam", ""),
    "away": e.get("strAwayTeam", ""),
    "competition": e.get("strLeague", "BRI Super League"),
    "venue": e.get("strVenue") or "GBLA",
    "kickoff": f"{e.get('dateEvent','')}T{e.get('strTime','19:00:00')}+07:00"
}

output = {"updated": datetime.utcnow().isoformat() + "Z", "next": next_match, "table": table}
with open("persib.json", "w") as f:
    json.dump(output, f, indent=2)
print(f"FINAL HYBRID OK - table {len(table)} tim, next {next_match['home']} vs {next_match['away']}")
