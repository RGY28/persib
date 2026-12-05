"""Update persib.json untuk launcher TV.

- Klasemen : Wikipedia (halaman Super League 2026-27), diparse pandas.
- Jadwal   : ESPN (API publik tidak resmi), pertandingan Persib terdekat.

Dua bagian itu gagal sendiri-sendiri: kalau salah satu error, nilai lamanya di
persib.json dipertahankan. Script baru exit 1 kalau KEDUANYA gagal.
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
WIB = timezone(timedelta(hours=7))
UA = {"User-Agent": "persib-tv-launcher/1.0 (github.com/RGY28/persib; personal project)"}

WIKI_URL = "https://en.wikipedia.org/wiki/2026%E2%80%9327_Super_League_(Indonesia)"
ESPN = "https://site.api.espn.com/apis/site/v2/sports/soccer"
ESPN_LEAGUE = "idn.1"
# Kalau pencarian otomatis ID Persib gagal, isi manual lewat env ESPN_TEAM_ID
# (ID ada di URL halaman tim di espn.com: .../team/_/id/<ID>/persib-bandung).
ESPN_TEAM_ID = os.environ.get("ESPN_TEAM_ID", "").strip()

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


# ---------------------------------------------------------------- klasemen
def fetch_table():
    html = http_get(WIKI_URL).text
    tables = pd.read_html(StringIO(html))
    print(f"[TABLE] {len(tables)} tabel di halaman")

    for i, df in enumerate(tables):
        # ratakan header bertingkat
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

        rows = []
        for _, r in df.iterrows():
            name = re.sub(r"\[.*?\]|\(.*?\)", "", str(r[team_col])).strip()
            if len(name) < 3 or name.lower() == "nan":
                continue
            try:
                played = int(float(r[pld_col]))
                pts = int(float(r[pts_col]))
            except (ValueError, TypeError):
                continue
            if 0 <= played <= 40 and 0 <= pts <= 130:
                rows.append({"team": name, "played": played, "points": pts})

        if len(rows) >= 16:
            # urutan baris Wikipedia sudah mengikuti tiebreak resmi, jadi jangan di-sort ulang
            for pos, row in enumerate(rows, start=1):
                row["pos"] = pos
            rows = [{"pos": r["pos"], "team": r["team"], "played": r["played"], "points": r["points"]} for r in rows]
            print(f"[TABLE] OK tabel ke-{i}: {len(rows)} tim, top3 = {[r['team'] for r in rows[:3]]}")
            return rows
        print(f"[TABLE] tabel ke-{i} kolomnya cocok tapi cuma {len(rows)} baris, dilewati")

    raise RuntimeError("tabel klasemen tidak ditemukan di halaman Wikipedia")


# ------------------------------------------------------------------ jadwal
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
    raise RuntimeError("Persib tidak ada di daftar tim ESPN idn.1 (isi ESPN_TEAM_ID manual)")


def fetch_next():
    tid = find_team_id()
    data = http_get(f"{ESPN}/all/teams/{tid}/schedule?fixture=true").json()
    events = data.get("events", []) or []
    print(f"[NEXT] {len(events)} event dari ESPN")

    now = datetime.now(timezone.utc)
    upcoming = []
    for ev in events:
        try:
            dt = parse_utc(ev["date"])
        except Exception:
            continue
        if dt > now - timedelta(hours=3):  # yang baru mulai (<3 jam) masih dianggap berjalan
            upcoming.append((dt, ev))
    if not upcoming:
        raise RuntimeError("tidak ada pertandingan mendatang di ESPN")
    upcoming.sort(key=lambda x: x[0])
    dt, ev = upcoming[0]

    comp = (ev.get("competitions") or [{}])[0]
    home = away = ""
    for c in comp.get("competitors", []):
        name = (c.get("team") or {}).get("displayName", "")
        if c.get("homeAway") == "home":
            home = name
        else:
            away = name
    if not home or not away:
        raise RuntimeError(f"nama tim tidak terbaca dari event: {str(ev)[:200]}")

    league = ev.get("league")
    competition = league.get("name") if isinstance(league, dict) else (league or "")
    competition = competition or "Persib"
    venue = (comp.get("venue") or {}).get("fullName") or ""

    nxt = {
        "home": home,
        "away": away,
        "competition": competition,
        "venue": venue,
        "kickoff": dt.astimezone(WIB).strftime("%Y-%m-%dT%H:%M:%S+07:00"),
    }
    print(f"[NEXT] OK {home} vs {away} | {nxt['kickoff']} | {competition} | {venue}")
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
