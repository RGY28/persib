import requests, json, sys
from datetime import datetime

# TheSportsDB - GRATIS, tanpa daftar, key publik = 3
# Kita AUTO-CARI league ID + team ID, bukan nebak

BASE = "https://www.thesportsdb.com/api/v1/json/3"

def get(url):
    r = requests.get(url, timeout=30)
    print(f"GET {url} -> {r.status_code}")
    try:
        data = r.json()
        print(f"  keys: {list(data.keys())}")
        return data
    except:
        print(f"  bukan JSON, awal: {r.text[:200]}")
        return {}

print("=== 1. CARI LEAGUE ID INDONESIA ===")
# Cari semua liga di Indonesia
leagues_data = get(f"{BASE}/search_all_leagues.php?c=Indonesia&s=Soccer")
leagues = leagues_data.get("countrys", []) or leagues_data.get("countries", []) or []
print(f"Dapet {len(leagues)} liga di Indonesia")
for l in leagues:
    print(f"  - {l.get('strLeague')} | id={l.get('idLeague')} | season={l.get('strCurrentSeason')}")

# Cari yang Super League / Liga 1
league_id = None
league_name = ""
for l in leagues:
    name = (l.get("strLeague") or "").lower()
    if "super league" in name or "liga 1" in name or "indonesian" in name:
        league_id = l.get("idLeague")
        league_name = l.get("strLeague")
        print(f"PILIH LEAGUE: {league_name} id={league_id}")
        break

if not league_id:
    # Kalau search_all_leagues gagal, coba search biasa
    print("search_all_leagues kosong, coba searchleagues.php")
    s = get(f"{BASE}/searchleagues.php?s=Super%20League")
    # Format beda, print aja, biar keliatan di log
    print(f"searchleagues result: {str(s)[:500]}")
    print("ERROR: League ID gak ketemu, STOP")
    sys.exit(1)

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
    print(f"ERROR: Table cuma dapet {len(table)} tim, kurang. STOP, gak bikin palsu.")
    print("Kemungkinan SportsDB belum update season 2026-2027, atau league_id salah. Liat log league di atas.")
    sys.exit(1)

print("=== 3. CARI PERSIB ID ===")
p = get(f"{BASE}/searchteams.php?t=Persib")
teams = p.get("teams", []) or []
persib_id = None
for tm in teams:
    print(f"  - {tm.get('strTeam')} id={tm.get('idTeam')}")
    if "Persib" in (tm.get("strTeam") or ""):
        persib_id = tm.get("idTeam")
        break

if not persib_id:
    print("ERROR: Persib gak ketemu di SportsDB, STOP")
    sys.exit(1)

print(f"=== 4. NEXT MATCH persib_id={persib_id} ===")
n = get(f"{BASE}/eventsnext.php?id={persib_id}")
events = n.get("events", []) or []
print(f"eventsnext dapet {len(events)} match")
next_match = None
if events:
    e = events[0]
    print(f"  {e.get('strHomeTeam')} vs {e.get('strAwayTeam')} | {e.get('dateEvent')} {e.get('strTime')} | {e.get('strLeague')} | {e.get('strVenue')}")
    next_match = {
        "home": e.get("strHomeTeam", ""),
        "away": e.get("strAwayTeam", ""),
        "competition": e.get("strLeague", "BRI Super League"),
        "venue": e.get("strVenue") or "GBLA",
        "kickoff": f"{e.get('dateEvent','')}T{e.get('strTime','19:00:00')}+07:00"
    }
else:
    print("ERROR: eventsnext kosong, STOP")
    sys.exit(1)

output = {
    "updated": datetime.utcnow().isoformat() + "Z",
    "next": next_match,
    "table": table
}
with open("persib.json", "w") as f:
    json.dump(output, f, indent=2)

print(f"FINAL SPORTSDB OK - table {len(table)} tim, next {next_match['home']} vs {next_match['away']}")
