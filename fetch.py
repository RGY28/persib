import os, requests, json, sys
from datetime import datetime

API_KEY = os.environ.get("API_FOOTBALL_KEY")
if not API_KEY:
    print("ERROR: API_FOOTBALL_KEY belum di-set")
    sys.exit(1)

HEADERS = {"x-apisports-key": API_KEY}
BASE = "https://v3.football.api-sports.io"
SEASON = 2026
LEAGUE_ID = 274

def get(url, params):
    r = requests.get(f"{BASE}{url}", headers=HEADERS, params=params, timeout=30)
    print(f"GET {url} {params} -> {r.status_code}")
    return r.json()

teams = get("/teams", {"search": "Persib"})
persib_id = None
for t in teams.get("response", []):
    if "Persib" in t["team"]["name"]:
        persib_id = t["team"]["id"]
        break
if not persib_id:
    print("Persib tidak ketemu")
    sys.exit(1)

standings_raw = get("/standings", {"league": LEAGUE_ID, "season": SEASON})
fixtures_next = get("/fixtures", {"team": persib_id, "season": SEASON, "next": 5})

table = []
try:
    rows = standings_raw["response"][0]["league"]["standings"][0]
    for row in rows:
        table.append({
            "pos": row["rank"],
            "team": row["team"]["name"],
            "played": row["all"]["played"],
            "points": row["points"]
        })
except Exception as e:
    print("Gagal parse table:", e)

next_match = {
    "home": "Persib Bandung",
    "away": "Lawan (contoh)",
    "competition": "BRI Liga 1",
    "venue": "GBLA",
    "kickoff": "2026-12-12T19:00:00+07:00"
}
try:
    cands = fixtures_next.get("response", [])
    if cands:
        m = cands[0]
        next_match = {
            "home": m["teams"]["home"]["name"],
            "away": m["teams"]["away"]["name"],
            "competition": m["league"]["name"],
            "venue": m["fixture"]["venue"]["name"] if m["fixture"]["venue"] else "GBLA",
            "kickoff": m["fixture"]["date"]
        }
except Exception as e:
    print("Gagal parse next:", e)

output = {
    "updated": datetime.utcnow().isoformat() + "Z",
    "next": next_match,
    "table": table
}

# INI YANG GW UBAH: langsung ke root, bukan ke data/
with open("persib.json", "w") as f:
    json.dump(output, f, indent=2)

print(f"OK - table: {len(table)} tim, next: {next_match['home']} vs {next_match['away']}")
