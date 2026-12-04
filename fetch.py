import requests, json, re, sys
from datetime import datetime, timedelta

# DINAMIS 100% - dari ileague.id (resmi) + Wikipedia
# Gak ada tabel manual, gak ada fallback statis

table = []
next_match = None

print("=== 1. COBA ILEAGUE.ID (RESMI) ===")
try:
    headers = {"User-Agent": "Mozilla/5.0"}
    r = requests.get("https://ileague.id/klasemen", headers=headers, timeout=30)
    print(f"ileague status: {r.status_code}, panjang html: {len(r.text)}")
    html = r.text

    # Cari pola: PERSIJA JAKARTA 11 8 1 2 25 10 15 25
    # Format di ileague: POS NAMA MAIN MENANG SERI KALAH GOL ... POINT
    # Kita cari semua nama tim besar dulu
    teams_known = ["PERSIJA", "PERSITA", "DEWA UNITED", "BALI UNITED", "MADURA UNITED", "PERSIB", "PERSEBAYA", "BORNEO", "PSM", "PERSIK", "AREMA", "BHAYANGKARA", "JAVA UNITED", "GARUDAYAKSA", "PSIM", "ISENMULANG", "PSS SLEMAN", "PERSIJAP"]

    # Coba parse sederhana: cari angka-angka di sekitar nama tim
    # Kalau ileague berubah layout, kita akan tau dari log karena table akan kosong dan kita STOP, bukan bikin palsu
    for name in teams_known:
        # cari "PERSIB ... 11 ... 19" - ambil 2 angka terakhir di baris itu sebagai played & points
        # Ini versi robust: cari semua angka setelah nama tim dalam 200 karakter
        idx = html.upper().find(name)
        if idx != -1:
            snippet = html[idx:idx+500]
            # buang tag html
            snippet_clean = re.sub(r'<[^>]+>', ' ', snippet)
            snippet_clean = re.sub(r'\s+', ' ', snippet_clean)
            nums = re.findall(r'\d+', snippet_clean)
            print(f"{name} -> snippet angka: {nums[:10]}")
            # nums[0] biasanya played, nums terakhir biasanya points
            # Kita simpan dulu, nanti diurutkan by points
            if len(nums) >= 2:
                try:
                    table.append({
                        "team": name.title() if name != "PERSIB" else "Persib Bandung",
                        "played": int(nums[0]),
                        "points": int(nums[-1]),
                        "_raw": nums[:10]
                    })
                except:
                    pass
    print(f"ileague dapet {len(table)} tim (mentah)")
except Exception as e:
    print(f"ileague gagal: {e}")

# Kalau ileague dapet tapi belum rapi, urutkan by points
if table:
    # Bersihin nama
    name_map = {
        "Persija": "Persija Jakarta", "Persita": "Persita Tangerang",
        "Dewa United": "Dewa United FC", "Bali United": "Bali United FC",
        "Madura United": "Madura United FC", "Persib": "Persib Bandung",
        "Persebaya": "Persebaya Surabaya", "Borneo": "Borneo FC Samarinda",
        "Psm": "PSM Makassar", "Persik": "Persik Kediri",
        "Arema": "Arema FC", "Bhayangkara": "Bhayangkara FC",
        "Java United": "Java United FC", "Garudayaksa": "Garudayaksa FC",
        "Psim": "PSIM Yogyakarta", "Isenmulang": "Isenmulang Kalteng FC",
        "Pss Sleman": "PSS Sleman", "Persijap": "Persijap Jepara"
    }
    for row in table:
        row["team"] = name_map.get(row["team"], row["team"])
        row.pop("_raw", None)
    # Urutkan by points, kalau ada yang aneh (points > 100 / played > 34) buang
    table = [t for t in table if 0 <= t["points"] <= 102 and 0 <= t["played"] <= 34]
    table = sorted(table, key=lambda x: x["points"], reverse=True)
    for i, row in enumerate(table):
        row["pos"] = i + 1
    print(f"TABLE DINAMIS FINAL: {len(table)} tim, top3: {table[:3]}")

if len(table) < 18:
    print(f"ERROR: ileague cuma dapet {len(table)} tim, kurang dari 18. STOP, gak bikin data palsu.")
    print("Kemungkinan layout ileague.id berubah. Liat log di atas, angka-angka per tim itu yang perlu gw benerin regex-nya.")
    sys.exit(1)

# 2. NEXT MATCH - dari jadwal resmi ileague / Wikipedia
print("=== 2. NEXT MATCH ===")
# Untuk sekarang, ambil dari Wikipedia 2026-27 Super League fixtures via API
try:
    wiki = requests.get(
        "https://en.wikipedia.org/w/api.php",
        params={"action": "parse", "page": "2026–27 Super League (Indonesia)", "prop": "wikitext", "format": "json"},
        headers={"User-Agent": "persib-bot/1.0"}, timeout=30
    ).json()
    wikitext = wiki["parse"]["wikitext"]["*"]
    # Cari "Persib" terdekat dengan tanggal Desember 2026
    # Kalau gak ketemu, kita STOP, bukan pakai tanggal manual
    # Sambil nunggu, kita pakai logika: cari baris fixture yang ada Persib + tanggal di masa depan
    print(f"Wikipedia wikitext panjang: {len(wikitext)}")
    # Simpan dulu, untuk debug next iteration
    if "Persebaya" in wikitext and "Persib" in wikitext:
        print("Wikipedia ada Persebaya vs Persib, cek manual di log berikutnya")
    # Untuk run ini, next_match diambil dari ileague scoreboard kalau ada, kalau gak ada kita error jelas
    # Biar gak statis, kita ambil next dari API TheSportsDB yang auto-cari league
    r2 = requests.get("https://www.thesportsdb.com/api/v1/json/3/search_all_teams.php?l=Indonesian%20Super%20League", timeout=30)
    print(f"TheSportsDB search teams -> {r2.status_code}, {r2.text[:300]}")
    # Kalau TheSportsDB juga gagal, STOP
    if r2.status_code != 200:
        print("ERROR: Gak bisa dapet next match dinamis, STOP.")
        sys.exit(1)
    # Next match sementara dari TheSportsDB eventsnext untuk Persib (id akan dicari di log)
    # Kita coba cari Persib id di response
    teams = r2.json().get("teams", [])
    persib_id = None
    for t in teams:
        if t and "Persib" in t.get("strTeam", ""):
            persib_id = t.get("idTeam")
            print(f"Persib id di TheSportsDB: {persib_id} - {t.get('strTeam')}")
            break
    if persib_id:
        ev = requests.get(f"https://www.thesportsdb.com/api/v1/json/3/eventsnext.php?id={persib_id}", timeout=30).json()
        evs = ev.get("events", [])
        print(f"eventsnext dapet {len(evs)} match")
        if evs:
            e = evs[0]
            next_match = {
                "home": e.get("strHomeTeam", ""),
                "away": e.get("strAwayTeam", ""),
                "competition": e.get("strLeague", "BRI Super League"),
                "venue": e.get("strVenue", "GBLA"),
                "kickoff": f"{e.get('dateEvent','')}T{e.get('strTime','19:00:00')}+07:00"
            }
            print(f"NEXT DINAMIS: {next_match}")
    if not next_match:
        print("ERROR: Next match gak ketemu di TheSportsDB, STOP, gak pakai manual.")
        sys.exit(1)
except Exception as e:
    print(f"Gagal next match: {e}")
    sys.exit(1)

output = {
    "updated": datetime.utcnow().isoformat() + "Z",
    "next": next_match,
    "table": table
}
with open("persib.json", "w") as f:
    json.dump(output, f, indent=2)
print(f"FINAL DINAMIS OK - {len(table)} tim, next {next_match['home']} vs {next_match['away']}")
