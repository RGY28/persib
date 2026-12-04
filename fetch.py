import os, requests, json, sys
from datetime import datetime

API_KEY = os.environ.get("API_FOOTBALL_KEY")
if not API_KEY:
    print("ERROR: API_FOOTBALL_KEY belum di-set")
    sys.exit(1)

HEADERS = {"x-apisports-key": API_KEY}
BASE = "https://v3.football.api-sports.io"
LEAGUE_ID = 274  # Super League Indonesia

def get(url, params):
    r = requests.get(f"{BASE}{url}", headers=HEADERS, params=params, timeout=30)
    print(f"GET {url} {params} -> {r.status_code}")
    data = r.json()
    if data.get("errors"):
        print("API ERRORS:", data["errors"])
    print(f"  results: {data.get('results')}, response len: {len(data.get('response', []))}")
    return data

# 1. Cari ID Persib
teams = get("/teams", {"search": "Persib"})
persib_id = None
for t in teams.get("response", []):
    if "Persib" in t["team"]["name"]:
        persib_id = t["team"]["id"]
        print(f"Ketemu: {t['team']['name']} id={persib_id}")
        break
if not persib_id:
    print("Persib tidak ketemu")
    sys.exit(1)

# 2. Coba season 2025 dulu (2025/26), kalau kosong coba 2026
table = []
used_season = None
for season in [2025, 2026]:
    print(f"--- Coba standings season {season} ---")
    standings_raw = get("/standings", {"league": LEAGUE_ID, "season": season})
    try:
        rows = standings_raw["response"][0]["league"]["standings"][0]
        if rows:
            print(f"DAPET! season {season} ada {len(rows)} tim")
            used_season = season
            for row in rows:
                table.append({
                    "pos": row["rank"],
                    "team": row["team"]["name"],
                    "played": row["all"]["played"],
                    "points": row["points"]
                })
            break
        else:
            print(f"Season {season} kosong, coba season berikutnya")
    except Exception as e:
        print(f"Gagal parse season {season}: {e}")

if not used_season:
    print("WARNING: Semua season kosong, cek LEAGUE_ID / API Key / limit")
    used_season = 2025

# 3. Fixture berikutnya pakai season yang ketemu
print(f"--- Coba fixtures season {used_season} ---")
fixtures_next = get("/fixtures", {"team": persib_id, "season": used_season, "next": 5})

next_match = {
    "home": "Persib Bandung",
    "away": "Lawan (contoh)",
    "competition": "BRI Liga 1",
    "venue": "GBLA",
    "kickoff": "2026-12-12T19:00:00+07:00"
}
try:
    cands = fixtures_next.get("response", [])
    print(f"Fixture next dapet {len(cands)} match")
    if cands:
        m = cands[0]
        next_match = {
            "home": m["teams"]["home"]["name"],
            "away": m["teams"]["away"]["name"],
            "competition": m["league"]["name"],
            "venue": m["fixture"]["venue"]["name"] if m["fixture"]["venue"] else "GBLA",
            "kickoff": m["fixture"]["date"]
        }
        print(f"NEXT: {next_match['home']} vs {next_match['away']} @ {next_match['kickoff']}")
    else:
        print("Fixture next kosong, pakai contoh dulu")
except Exception as e:
    print(f"Gagal parse next: {e}")

output = {
    "updated": datetime.utcnow().isoformat() + "Z",
    "next": next_match,
    "table": table
}

with open("persib.json", "w") as f:
    json.dump(output, f, indent=2)

print(f"FINAL OK - season {used_season}, table: {len(table)} tim")
