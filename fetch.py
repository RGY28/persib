import requests, json, sys
from datetime import datetime, timedelta

# VERSI MURNI DINAMIS - TANPA FALLBACK STATIS
# Kalau ESPN gagal, kita mau tau, bukan ditutupin pakai data manual

table = []

# 1. KLASMEN - ESPN ONLY
print("=== COBA ESPN STANDINGS ===")
r = requests.get("https://site.api.espn.com/apis/site/v2/sports/soccer/idn.1/standings", timeout=30)
print(f"Status: {r.status_code}")
print(f"Response awal: {r.text[:500]}")

data = r.json()
# Coba 2 format ESPN yang mungkin
entries = []
try:
    entries = data["children"][0]["standings"]["entries"]
    print(f"Format 1 ketemu: {len(entries)} tim")
except Exception as e1:
    print(f"Format 1 gagal: {e1}")
    try:
        entries = data["standings"]["entries"]
        print(f"Format 2 ketemu: {len(entries)} tim")
    except Exception as e2:
        print(f"Format 2 gagal: {e2}")
        print(f"Keys yang ada: {list(data.keys())}")
        sys.exit(1)

if not entries:
    print("ERROR: ESPN standings kosong, STOP. Gak bikin data palsu.")
    sys.exit(1)

for e in entries:
    stats = {s["name"]: s["value"] for s in e["stats"]}
    table.append({
        "pos": len(table) + 1,
        "team": e["team"]["displayName"],
        "played": int(stats.get("gamesPlayed", 0)),
        "points": int(stats.get("points", 0))
    })

print(f"TABLE DINAMIS DAPET {len(table)} tim, top 3: {table[:3]}")

# 2. NEXT MATCH - ESPN ONLY
print("=== COBA ESPN SCOREBOARD ===")
next_match = None
for day_offset in range(0, 14):
    date = (datetime.utcnow() + timedelta(days=day_offset)).strftime("%Y%m%d")
    r2 = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/soccer/idn.1/scoreboard?dates={date}", timeout=30)
    data2 = r2.json()
    for ev in data2.get("events", []):
        if "Persib" in ev.get("name", ""):
            comp = ev["competitions"][0]
            home = away = ""
            for c in comp["competitors"]:
                if c.get("homeAway") == "home":
                    home = c["team"]["displayName"]
                if c.get("homeAway") == "away":
                    away = c["team"]["displayName"]
            next_match = {
                "home": home,
                "away": away,
                "competition": "BRI Super League",
                "venue": comp.get("venue", {}).get("fullName", "GBLA") if comp.get("venue") else "GBLA",
                "kickoff": ev["date"]
            }
            print(f"NEXT DINAMIS ketemu: {home} vs {away} @ {ev['date']}")
            break
    if next_match:
        break

if not next_match:
    print("ERROR: Next Persib gak ketemu 14 hari ke depan, STOP. Gak bikin data palsu.")
    sys.exit(1)

output = {
    "updated": datetime.utcnow().isoformat() + "Z",
    "next": next_match,
    "table": table
}

with open("persib.json", "w") as f:
    json.dump(output, f, indent=2)

print(f"FINAL DINAMIS OK - table: {len(table)} tim")
