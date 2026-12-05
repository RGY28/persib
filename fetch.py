"""Update persib.json untuk launcher TV.

- Klasemen : Wikipedia (Super League 2026-27), wajib 18 tim.
- Jadwal   : ESPN (semua kompetisi, beberapa endpoint dicoba) + jadwal.json (manual).
             Diambil satu laga terdekat/sedang berjalan dari semua kompetisi.

Tiap bagian gagal sendiri-sendiri; script baru exit 1 kalau KEDUANYA gagal.
"""
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from io import StringIO

import pandas as pd
import requests

OUT = "persib.json"
SCHEDULE = "jadwal.json"
WIB = timezone(timedelta(hours=7))
UA = {"User-Agent": "persib-tv-launcher/1.0 (github.com/RGY28/persib; personal project)"}

WIKI_URL = "https://en.wikipedia.org/wiki/2026%E2%80%9327_Super_League_(Indonesia)"
EXPECTED_TEAMS = 18
ESPN = "https://site.api.espn.com/apis/site/v2/sports/soccer"
ESPN_LEAGUE = "idn.1"
# Kalau pencarian otomatis ID Persib gagal, isi lewat env ESPN_TEAM_ID.
ESPN_TEAM_ID = os.environ.get("ESPN_TEAM_ID", "").strip()
STOPWORDS = {"fc", "united", "city", "club", "fk", "afc", "sc"}

BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


def http_get(url):
    r = requests.get(url, headers=UA, timeout=30)
    print(f"GET {url} -> {r.status_code}")
    if not r.ok:
        print(f"  body: {r.text[:200]!r}")
    r.raise_for_status()
    return r


def parse_utc(s):
    s = str(s).strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M%z")


def num(x):
    """Ambil angka di awal sel, abaikan catatan kaki seperti '12[a]'."""
    m = re.match(r"\s*[-+]?\d+", str(x).replace("\u2212", "-"))
    return int(m.group(0)) if m else None


# ---------------------------------------------------------------- klasemen
def clean_team(raw):
    return re.sub(r"\[.*?\]|\(.*?\)|[*\u2020\u2021]", "", str(raw)).strip()


def fetch_table():
    html = http_get(WIKI_URL).text
    tables = pd.read_html(StringIO(html))
    print(f"[TABLE] {len(tables)} tabel di halaman")
    problems = []

    for i, df in enumerate(tables):
        df.columns = [
            " ".join(str(x) for x in c) if isinstance(c, tuple) else str(c)
            for c in df.columns
        ]
        low = {c: c.lower().strip() for c in df.columns}
        team_col = next((c for c, l in low.items() if "team" in l), None)
        pld_col = next((c for c, l in low.items() if l in ("pld", "p", "mp") or l.endswith(" pld")), None)
        pts_col = next((c for c, l in low.items() if l in ("pts", "points") or l.endswith(" pts")), None)
        if not (team_col and pld_col and pts_col):
            continue

        print(f"[TABLE] kandidat tabel ke-{i}: kolom team={team_col!r} pld={pld_col!r} pts={pts_col!r}, {len(df)} baris mentah")
        rows, seen = [], set()
        for _, r in df.iterrows():
            raw_team, raw_pld, raw_pts = r[team_col], r[pld_col], r[pts_col]
            name = clean_team(raw_team)
            played, pts = num(raw_pld), num(raw_pts)
            reason = None
            if len(name) < 3 or name.lower() == "nan":
                reason = "nama kosong"
            elif played is None or pts is None:
                reason = "angka tidak terbaca"
            elif not (0 <= played <= 40 and 0 <= pts <= 130):
                reason = "angka di luar rentang"
            elif name in seen:
                reason = "duplikat"
            if reason:
                print(f"[TABLE]   DIBUANG ({reason}): team={raw_team!r} pld={raw_pld!r} pts={raw_pts!r}")
                continue
            seen.add(name)
            rows.append({"team": name, "played": played, "points": pts})

        print(f"[TABLE]   hasil tabel ke-{i}: {len(rows)} tim")
        if len(rows) == EXPECTED_TEAMS:
            out = [{"pos": n, "team": r["team"], "played": r["played"], "points": r["points"]}
                   for n, r in enumerate(rows, start=1)]
            print(f"[TABLE] OK: {EXPECTED_TEAMS} tim. Semua: {[r['team'] for r in out]}")
            return out
        problems.append(f"tabel {i}: {len(rows)} tim")

    raise RuntimeError(f"tidak ada tabel dengan tepat {EXPECTED_TEAMS} tim ({'; '.join(problems) or 'tidak ada kandidat'})")


# ------------------------------------------------------------------ jadwal
def opponent(c):
    return c["away"].lower() if "persib" in c["home"].lower() else c["home"].lower()


def tokens(c):
    return set(re.findall(r"\w+", opponent(c))) - STOPWORDS


def same_fixture(a, b):
    return abs(a["dt"] - b["dt"]) <= timedelta(days=7) and bool(tokens(a) & tokens(b))


def find_team_id():
    if ESPN_TEAM_ID:
        print(f"[NEXT] pakai ESPN_TEAM_ID manual = {ESPN_TEAM_ID}")
        return ESPN_TEAM_ID
    data = http_get(f"{ESPN}/{ESPN_LEAGUE}/teams").json()
    for sport in data.get("sports", []):
        for lg in sport.get("leagues", []):
            for t in lg.get("teams", []):
                team = t.get("team", t)
                names = " ".join(
                    str(team.get(k, "")) for k in ("displayName", "name", "shortDisplayName", "location")
                ).lower()
                if "persib" in names:
                    print(f"[NEXT] Persib id = {team.get('id')} ({team.get('displayName')})")
                    return str(team["id"])
    raise RuntimeError("Persib tidak ada di daftar tim ESPN idn.1")


def espn_events(tid):
    """Coba beberapa endpoint, gabungkan hasilnya."""
    urls = [
        f"{ESPN}/all/teams/{tid}/schedule?fixture=true",
        f"{ESPN}/all/teams/{tid}/schedule",
        f"{ESPN}/{ESPN_LEAGUE}/teams/{tid}/schedule?fixture=true",
        f"{ESPN}/{ESPN_LEAGUE}/teams/{tid}",
    ]
    found, seen = [], set()
    for url in urls:
        try:
            data = http_get(url).json()
        except Exception as e:
            print(f"[NEXT]   gagal: {e!r}")
            continue
        evs = data.get("events") if isinstance(data.get("events"), list) else []
        nxt = (data.get("team") or {}).get("nextEvent")
        if isinstance(nxt, list):
            evs = evs + nxt
        print(f"[NEXT]   {len(evs)} event | kunci respons: {sorted(data.keys())}")
        for ev in evs:
            key = ev.get("id") or ev.get("date")
            if key in seen:
                continue
            seen.add(key)
            found.append(ev)
    return found


def espn_candidate(ev):
    dt = parse_utc(ev["date"])
    comp = (ev.get("competitions") or [{}])[0]
    home = away = ""
    for c in comp.get("competitors", []):
        name = (c.get("team") or {}).get("displayName", "")
        if c.get("homeAway") == "home":
            home = name
        else:
            away = name
    if not (home and away):
        n = str(ev.get("name", ""))
        if " at " in n:
            away, home = [p.strip() for p in n.split(" at ", 1)]
        elif " vs " in n:
            home, away = [p.strip() for p in n.split(" vs ", 1)]
    if not (home and away):
        return None
    league = ev.get("league") or comp.get("league")
    competition = (league.get("name") if isinstance(league, dict) else league) or ""
    venue = (comp.get("venue") or {}).get("fullName") or ""
    return {"dt": dt, "home": home, "away": away, "competition": competition or "Persib",
            "venue": venue, "src": "espn", "raw": ev}


def load_schedule():
    if not os.path.exists(SCHEDULE):
        print(f"[NEXT] {SCHEDULE} tidak ada")
        return []
    with open(SCHEDULE, encoding="utf-8") as f:
        data = json.load(f)
    items = data.get("matches", []) if isinstance(data, dict) else data
    out = []
    for m in items:
        try:
            out.append({"dt": parse_utc(m["kickoff"]), "home": m["home"], "away": m["away"],
                        "competition": m.get("competition", "Persib"), "venue": m.get("venue", ""),
                        "src": "jadwal.json"})
        except Exception as e:
            print(f"[NEXT]   baris jadwal.json dilewati ({e!r}): {m}")
    print(f"[NEXT] jadwal.json: {len(out)} laga")
    return out


def fetch_next():
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=3)  # laga yang baru mulai (<3 jam) dianggap sedang berjalan

    espn_c = []
    try:
        for ev in espn_events(find_team_id()):
            try:
                c = espn_candidate(ev)
            except Exception as e:
                print(f"[NEXT]   event ESPN dilewati: {e!r}")
                continue
            if c:
                espn_c.append(c)
        up = sorted((c for c in espn_c if c["dt"] > cutoff), key=lambda c: c["dt"])
        print(f"[NEXT] ESPN: {len(espn_c)} laga terbaca, {len(up)} mendatang")
        for c in up[:3]:
            print(f"[NEXT]   ESPN {c['dt'].astimezone(WIB):%d %b %H:%M} {c['home']} vs {c['away']} [{c['competition']}]")
        if up:
            print(f"[NEXT]   contoh event mentah: {json.dumps(up[0]['raw'])[:600]}")
        else:
            print("[NEXT] ESPN tidak punya laga mendatang, andalkan jadwal.json")
    except Exception as e:
        print(f"[NEXT] ESPN gagal: {e!r}")

    sched = [s for s in load_schedule() if not any(same_fixture(s, e) for e in espn_c)]
    upcoming = sorted((c for c in espn_c + sched if c["dt"] > cutoff), key=lambda c: c["dt"])
    if not upcoming:
        raise RuntimeError("tidak ada laga mendatang di ESPN maupun jadwal.json")

    c = upcoming[0]
    nxt = {
        "home": c["home"],
        "away": c["away"],
        "competition": c["competition"],
        "venue": c["venue"],
        "kickoff": c["dt"].astimezone(WIB).strftime("%Y-%m-%dT%H:%M:%S+07:00"),
    }
    print(f"[NEXT] OK (sumber {c['src']}): {nxt['home']} vs {nxt['away']} | {nxt['kickoff']} | {nxt['competition']} | {nxt['venue']}")
    return nxt


# -------------------------------------------------------------------- main
def main():
    old = {}
    if os.path.exists(OUT):
        try:
            with open(OUT, encoding="utf-8") as f:
                old = json.load(f)
        except Exception:
            old = {}

    new = {"next": old.get("next"), "table": old.get("table", [])}
    status = {}

    try:
        new["table"] = fetch_table()
        status["table"] = "OK"
    except Exception as e:
        status["table"] = f"GAGAL ({e!r})"
        print(f"[TABLE] GAGAL: {e!r}")
        if len(new["table"]) != EXPECTED_TEAMS:
            print("[TABLE] tabel lama tidak lengkap, dikosongkan (lebih baik kosong daripada salah)")
            new["table"] = []

    try:
        new["next"] = fetch_next()
        status["next"] = "OK"
    except Exception as e:
        status["next"] = f"GAGAL ({e!r})"
        print(f"[NEXT] GAGAL: {e!r}")

    print(f"RINGKASAN: klasemen={status['table']} | jadwal={status['next']}")

    if status["table"] != "OK" and status["next"] != "OK":
        sys.exit(1)

    if new["next"] == old.get("next") and new["table"] == old.get("table") and old.get("updated"):
        print("Tidak ada perubahan data, file tidak ditulis.")
        return

    now = datetime.now(WIB)
    out = {
        "updated": f"{now.day} {BULAN[now.month - 1]} {now:%H:%M}",
        "next": new["next"],
        "table": new["table"],
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print(f"Ditulis {OUT}: {len(out['table'])} tim, updated = {out['updated']}")


if __name__ == "__main__":
    main()
