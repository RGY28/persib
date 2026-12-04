import requests, json, sys
from datetime import datetime

BASE = "https://www.thesportsdb.com/api/v1/json/123"

def get(url):
    r = requests.get(url, timeout=30)
    print(f"GET {url} -> {r.status_code}")
    # Buat lookuptable, print raw-nya biar ketauan kalau bukan JSON
    if "lookuptable" in url:
        print(f"  raw awal (200 char): {r.text[:200]}")
    try:
        data = r.json()
        print(f"  keys: {list(data.keys())}")
        return data
    except:
        print(f"  GAGAL PARSE JSON, ini bukan JSON")
        return {}

print("=== 1. CARI LEAGUE ID ===")
leagues_data = get(f"{BASE}/search_all_leagues.php?c=Indonesia&s=Soccer")
leagues = leagues_data.get("countrys", []) or leagues_data.get("countries", []) or []
for l in leagues:
    print(f"  - {l.get('strLeague')} | id={l.get('idLeague')}")

# FIX: Cari Super League dulu, SKIP Championship & Cup
league_id = None
for l in leagues:
    name = (l.get("strLeague") or "").lower()
    if "super league" in name:
        league_id = l.get("idLeague")
        print(f"PILIH LEAGUE: {l.get('strLeague')} id={league_id} <- INI YANG BENER")
        break

if not league_id:
    # Kalau Super League gak ketemu, pakai ID yang udah ketauan dari log lu: 4790
    print("Super League gak ketemu di list, pakai ID dari log: 4790")
    league_id = "4790"

print(f"=== 2. KLASMEN league_id={league_id} ===")
table = []
for season in ["2026-2027", "2025-2026"]:
    print(f"-- Coba season {season} --")
    t = get(f"{BASE}/lookuptable.php?l={league_id}&s={season}")
    rows = t.get("table", [])
    print(f"  table rows: {len(rows)}")
    if rows:
        for row in rows:
            print(f"    {row.get('intRank')} {row.get('strTeam')} P={row.get('intPlayed')} Pts={row.get('intPoints')}")
            table.append({
                "pos": int(row.get("intRank", 0)),
                "team": row.get("strTeam", ""),
                "played": int(row.get("intPlayed", 0) or 0),
                "points": int(row.get("intPoints", 0) or 0)
            })
        print(f"DAPET! season {season} ada {len(table)} tim")
        break

if len(table) < 10:
    print(f"ERROR: Table cuma {len(table)} tim, STOP")
    sys.exit(1)

print("=== 3. CARI PERSIB ===")
p = get(f"{BASE}/searchteams.php?t=Persib")
teams = p.get("teams", []) or []
persib_id = None
for tm in teams:
    print(f"  - {tm.get('strTeam')} id={tm.get('idTeam')}")
    if "Persib" in (tm.get("strTeam") or ""):
        persib_id = tm.get("idTeam")
        break
if not persib_id:
    print("ERROR: Persib gak ketemu")
    sys.exit(1)

print(f"=== 4. NEXT MATCH persib_id={persib_id} ===")
n = get(f"{BASE}/eventsnext.php?id={persib_id}")
events = n.get("events", []) or []
print(f"eventsnext dapet {len(events)} match")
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

output = {
    "updated": datetime.utcnow().isoformat() + "Z",
    "next": next_match,
    "table": table
}
with open("persib.json", "w") as f:
    json.dump(output, f, indent=2)
print(f"FINAL SPORTSDB OK - table {len(table)} tim, next {next_match['home']} vs {next_match['away']}")
