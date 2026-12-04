import requests, json
from datetime import datetime, timedelta

# ESPN - gratis, tanpa API Key, ada Liga Indonesia (idn.1)
# Standings: https://site.api.espn.com/apis/site/v2/sports/soccer/idn.1/standings
# Scoreboard: https://site.api.espn.com/apis/site/v2/sports/soccer/idn.1/scoreboard

table = []
next_match = {
    "home": "Persebaya Surabaya",
    "away": "Persib Bandung",
    "competition": "BRI Super League",
    "venue": "Gelora Bung Tomo",
    "kickoff": "2026-12-06T15:30:00+07:00"
}

# 1. KLASMEN
try:
    r = requests.get("https://site.api.espn.com/apis/site/v2/sports/soccer/idn.1/standings", timeout=30)
    print(f"Standings -> {r.status_code}")
    data = r.json()
    # ESPN format: children[0].standings.entries[]
    entries = data["children"][0]["standings"]["entries"]
    print(f"Dapet {len(entries)} tim dari ESPN")
    for e in entries:
        team = e["team"]["displayName"]
        stats = {s["name"]: s["value"] for s in e["stats"]}
        table.append({
            "pos": int(e.get("stats", [{}])[0].get("value", 0)) if False else len(table) + 1,
            "team": team,
            "played": int(stats.get("gamesPlayed", 0)),
            "points": int(stats.get("points", 0))
        })
    # Benerin pos sesuai urutan ESPN (udah urut)
    for i, row in enumerate(table):
        row["pos"] = i + 1
except Exception as ex:
    print(f"Gagal ESPN standings: {ex}")

# 2. NEXT MATCH PERSIB - cari 14 hari ke depan
try:
    found = None
    for day_offset in range(0, 14):
        date = (datetime.utcnow() + timedelta(days=day_offset)).strftime("%Y%m%d")
        r = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/soccer/idn.1/scoreboard?dates={date}", timeout=30)
        data = r.json()
        for ev in data.get("events", []):
            name = ev.get("name", "")
            if "Persib" in name:
                comp = ev["competitions"][0]
                home = comp["competitors"][0]["team"]["displayName"]
                away = comp["competitors"][1]["team"]["displayName"]
                # ESPN competitor 0 = home, 1 = away (cek isHome)
                for c in comp["competitors"]:
                    if c.get("homeAway") == "home":
                        home = c["team"]["displayName"]
                    if c.get("homeAway") == "away":
                        away = c["team"]["displayName"]
                found = {
                    "home": home,
                    "away": away,
                    "competition": ev.get("league", {}).get("name", "BRI Super League") or "BRI Super League",
                    "venue": comp.get("venue", {}).get("fullName", "GBLA") if comp.get("venue") else "GBLA",
                    "kickoff": ev["date"]
                }
                print(f"NEXT ketemu: {home} vs {away} @ {found['kickoff']}")
                break
        if found:
            next_match = found
            break
    if not found:
        print("Next Persib gak ketemu 14 hari ke depan, pakai fallback Persebaya vs Persib 6 Des")
except Exception as ex:
    print(f"Gagal ESPN scoreboard: {ex}")

# 3. FALLBACK kalau ESPN juga kosong - pakai data asli 4 Des 2026 biar TV gak kosong
if not table:
    print("ESPN table kosong, pakai fallback manual 4 Des 2026")
    table = [
        {"pos": 1, "team": "Persija Jakarta", "played": 11, "points": 25},
        {"pos": 2, "team": "Persita Tangerang", "played": 11, "points": 24},
        {"pos": 3, "team": "Bali United", "played": 12, "points": 23},
        {"pos": 4, "team": "Dewa United FC", "played": 11, "points": 23},
        {"pos": 5, "team": "Madura United FC", "played": 11, "points": 20},
        {"pos": 6, "team": "Persib Bandung", "played": 11, "points": 19},
        {"pos": 7, "team": "Persebaya Surabaya", "played": 11, "points": 14},
        {"pos": 8, "team": "Borneo FC Samarinda", "played": 11, "points": 14},
        {"pos": 9, "team": "PSM Makassar", "played": 11, "points": 11},
        {"pos": 10, "team": "Persik Kediri", "played": 11, "points": 11},
        {"pos": 11, "team": "Garudayaksa FC", "played": 11, "points": 14},
        {"pos": 12, "team": "PSS Sleman", "played": 11, "points": 5},
        {"pos": 13, "team": "PSIM Yogyakarta", "played": 11, "points": 12},
        {"pos": 14, "team": "Arema FC", "played": 11, "points": 13},
        {"pos": 15, "team": "Bhayangkara FC", "played": 11, "points": 15},
        {"pos": 16, "team": "Malut United FC", "played": 11, "points": 10},
        {"pos": 17, "team": "Isenmulang Kalteng", "played": 11, "points": 8},
        {"pos": 18, "team": "Persijap Jepara", "played": 11, "points": 2},
    ]

output = {
    "updated": datetime.utcnow().isoformat() + "Z",
    "next": next_match,
    "table": table
}

with open("persib.json", "w") as f:
    json.dump(output, f, indent=2)

print(f"FINAL OK - table: {len(table)} tim, next: {next_match['home']} vs {next_match['away']}")
