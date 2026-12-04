import requests
import json
import sys
import re
from datetime import datetime, timezone

BASE = "https://thesportsdb.com"

def get(url):
    r = requests.get(url, timeout=30)
    print(f"GET {url} -> {r.status_code}")
    try:
        return r.json()
    except Exception:
        print(f"  bukan JSON: {r.text[:200]}")
        return {}

print("=== 1. KLASMEN DARI WIKIPEDIA (FULL 18 TIM, DINAMIS) ===")
table = []
try:
    wiki = requests.get(
        "https://wikipedia.org",
        params={
            "action": "parse",
            "page": "2026–27 Super League (Indonesia)",
            "prop": "wikitext",
            "format": "json"
        },
        headers={"User-Agent": "persib-bot/1.0 (https://github.com)"},
        timeout=30
    ).json()

    
    text = wiki["parse"]["wikitext"]["*"]
    print(f"Wikipedia wikitext panjang: {len(text)}")

    # 1. Ambil daftar kode tim dari template Sports table (team1=PSJ, team2=PTR, dst.)
    team_codes = re.findall(r"\|\s*team(\d+)\s*=\s*([A-Z0-9]+)", text)

    # Helper untuk mengambil nilai angka dari parameter template
    def get_val(param, default=0):
        m = re.search(rf"\|\s*{param}\s*=\s*(-?\d+)", text)
        return int(m.group(1)) if m else default

    for _, code in team_codes:
        # Ambil baris nama tim (contoh: |name_SIB=[[Persib Bandung|Persib]])
        name_match = re.search(rf"\|\s*name_{code}\s*=\s*([^\n\|]+(?:\|[^\n\]]+)?)", text)
        if not name_match:
            continue
        
        raw_name = name_match.group(1)
        # Jika formatnya [[Nama Lengkap|Nama Pendek]], ambil Nama Pendek setelah tanda '|'
        if "|" in raw_name:
            raw_name = raw_name.split("|")[-1]
        clean_name = re.sub(r"[\[\]\{\}]", "", raw_name).strip()

        w = get_val(f"win_{code}")
        d = get_val(f"draw_{code}")
        l = get_val(f"loss_{code}")
        gf = get_val(f"gf_{code}")
        ga = get_val(f"ga_{code}")
        adj = get_val(f"adjust_points_{code}")  # Pengurangan poin sanksi jika ada

        played = w + d + l
        gd = gf - ga
        pts = (w * 3) + d + adj

        table.append({
            "team": clean_name,
            "played": played,
            "win": w,
            "draw": d,
            "loss": l,
            "gf": gf,
            "ga": ga,
            "gd": gd,
            "points": pts
        })

    # Urutkan klasemen berdasarkan Poin -> Selisih Gol (GD) -> Gol Memasukkan (GF)
    table = sorted(table, key=lambda x: (x["points"], x["gd"], x["gf"]), reverse=True)
    for i, row in enumerate(table):
        row["pos"] = i + 1

    print(f"TABLE WIKIPEDIA FINAL: {len(table)} tim")
    for t in table:
        print(f"  {t['pos']}. {t['team']} | P={t['played']} | GD={t['gd']} | Pts={t['points']}")

except Exception as e:
    print(f"Gagal Wikipedia: {e}")
    import traceback
    traceback.print_exc()

if len(table) < 18:
    print(f"ERROR: Wikipedia cuma dapet {len(table)} tim, STOP, gak bikin palsu")
    sys.exit(1)

# Filter klasemen: hanya ambil 2 teratas, posisi Persib, dan 2 terbawah
total_teams = len(table)
summary_table = [
    row for i, row in enumerate(table)
    if i < 2 or i >= total_teams - 2 or "Persib" in row["team"]
]

print("\n=== 2. NEXT MATCH DARI SPORTSDB ===")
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
    "kickoff": f"{e.get('dateEvent', '')}T{e.get('strTime', '19:00:00')}+07:00"
}

output = {
    "updated": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    "next": next_match,
    "table": summary_table,      # Klasemen ringkas (2 atas, Persib, 2 bawah)
    "full_table": table          # Opsional: simpan full 18 tim jika sewaktu-waktu butuh
}

with open("persib.json", "w", encoding="utf-8") as f:
    json.dump(output, f, indent=2, ensure_ascii=False)

print(f"\nFINAL HYBRID OK - ringkas {len(summary_table)} tim (full {len(table)} tim), next {next_match['home']} vs {next_match['away']}")
