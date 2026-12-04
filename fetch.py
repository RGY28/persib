import requests, json, sys, re
from datetime import datetime

BASE = "https://www.thesportsdb.com/api/v1/json/123"

def get(url):
    r = requests.get(url, timeout=30)
    print(f"GET {url} -> {r.status_code}")
    try:
        return r.json()
    except:
        print(f"  bukan JSON: {r.text[:200]}")
        return {}

print("=== 1. KLASMEN DARI WIKIPEDIA (FULL 18 TIM, DINAMIS) ===")
# Wikipedia 2026-27 Super League, tabelnya update tiap match, bukan statis
# Kita ambil wikitext-nya, bukan copy-paste manual
table = []
try:
    wiki = requests.get(
        "https://en.wikipedia.org/w/api.php",
        params={"action": "parse", "page": "2026–27 Super League (Indonesia)", "prop": "wikitext", "format": "json"},
        headers={"User-Agent": "persib-bot/1.0"}, timeout=30
    ).json()
    text = wiki["parse"]["wikitext"]["*"]
    print(f"Wikipedia wikitext panjang: {len(text)}")

    # Cari template klasemen: cari baris yang ada nama tim + angka Pld + Pts
    # Format di Wikipedia: |1 | [[Persija Jakarta]] ||11 ||8 ||1 ||2 ||25 ||10 ||+15 ||'''25'''
    # Kita pakai cara robust: cari semua blok tim
    # Pola: |pos | [[Nama Tim]] ||played ||W ||D ||L ||GF ||GA ||GD ||'''points'''
    pattern = re.compile(r"\|\s*\d+\s*\|\s*\[\[([^\]]+)\]\]\s*\|\|(\d+)\s*\|\|\d+\s*\|\|\d+\s*\|\|\d+\s*\|\|\d+\s*\|\|\d+\s*\|\|[^\|]*\|\|'''(\d+)'''", re.M)
    matches = pattern.findall(text)
    print(f"Regex Wikipedia dapet {len(matches)} tim")
    for name, played, pts in matches:
        # Bersihin nama: "Persija Jakarta" tetap, "Persib Bandung" tetap
        clean = name.split("|")[-1].strip()
        print(f"  {clean} P={played} Pts={pts}")
        table.append({"team": clean, "played": int(played), "points": int(pts)})

    # Kalau regex di atas gagal karena format beda, coba cara kedua: cari HTML table
    if len(table) < 10:
        print("Regex 1 gagal, coba parse HTML Wikipedia")
        html = requests.get("https://en.wikipedia.org/wiki/2026%E2%80%9327_Super_League_(Indonesia)", headers={"User-Agent": "persib-bot/1.0"}, timeout=30).text
        # Cari <tr> yang ada Persija, Persita, dll
        rows = re.findall(r"<tr.*?</tr>", html, re.S)
        print(f"HTML rows total: {len(rows)}")
        for row in rows:
            # Ambil teks bersih
            txt = re.sub(r"<[^>]+>", " ", row)
            txt = re.sub(r"\s+", " ", txt).strip()
            # Contoh txt: "1 Persija Jakarta 11 8 1 2 25 10 +15 25"
            m = re.match(r"(\d+)\s+([A-Za-z ]+?)\s+(\d+)\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+[+-]?\d+\s+(\d+)", txt)
            if m:
                pos, name, played, pts = m.groups()
                print(f"  HTML: {name.strip()} P={played} Pts={pts}")
                table.append({"team": name.strip(), "played": int(played), "points": int(pts)})
        # Hapus duplikat, ambil yang pertama per tim
        seen = {}
        for t in table:
            if t["team"] not in seen:
                seen[t["team"]] = t
        table = list(seen.values())

    # Urutkan + kasih pos
    table = sorted(table, key=lambda x: x["points"], reverse=True)
    for i, row in enumerate(table):
        row["pos"] = i + 1
    print(f"TABLE WIKIPEDIA FINAL: {len(table)} tim, top3: {table[:3]}")

except Exception as e:
    print(f"Gagal Wikipedia: {e}")
    import traceback; traceback.print_exc()

if len(table) < 10:
    print(f"ERROR: Wikipedia cuma dapet {len(table)} tim, STOP, gak bikin palsu")
    sys.exit(1)

print("=== 2. NEXT MATCH DARI SPORTSDB (CUMA 1 MATCH, GAK KENA LIMIT 5) ===")
p = get(f"{BASE}/searchteams.php?t=Persib")
teams = p.get("teams", []) or []
persib_id = None
for tm in teams:
    if "Persib" in (tm.get("strTeam") or ""):
        persib_id = tm.get("idTeam")
        print(f"Persib id={persib_id}")
        break
if not persib_id:
    print("ERROR: Persib gak ketemu")
    sys.exit(1)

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
print(f"FINAL HYBRID OK - table {len(table)} tim, next {next_match['home']} vs {next_match['away']}")
