#!/usr/bin/env python3
"""
lead_hunter.py  -  Keyless OSM local-business lead hunter (no API key, no quota).
Finds businesses in a category/area and surfaces the "prime leads": those with NO website.
Pure stdlib (urllib, csv, json, argparse). Verified working on Windows.

Part of the BizLeadEngine (see engine.py) - "the only effective + profitable money engine" upgrade.
"""
import argparse
import csv
import json
import sys
import time
import urllib.parse
import urllib.request

NOMINATIM = "https://nominatim.openstreetmap.org/search"
OVERPASS_MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]
UA = "BizLeadEngine/1.0 (Thabang local lead gen; contact lehauthabang@gmail.com)"


def geocode(area):
    q = urllib.parse.urlencode({"q": area, "format": "json", "limit": "1"})
    url = f"{NOMINATIM}?{q}"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.load(r)
            if data:
                return float(data[0]["lat"]), float(data[0]["lon"]), data[0].get("display_name", area)
        except Exception as e:
            print(f"  geocode attempt {attempt+1} failed: {e}", file=sys.stderr)
            time.sleep(2)
    return None, None, area


def build_overpass(tag_query, radius, lat, lon):
    # CRITICAL: apply (around:...) to EACH clause, not wrapping the union.
    # Each clause may be "key" or "key=value"; build the correct Overpass filter.
    clauses = [c.strip() for c in tag_query.split(";") if c.strip()]
    body = ""
    for c in clauses:
        if "=" in c:
            k, v = c.split("=", 1)
            filt = f'["{k}"="{v}"]'
        else:
            filt = f'["{c}"]'
        body += f'  node{filt}(around:{radius},{lat},{lon});\n'
        body += f'  way{filt}(around:{radius},{lat},{lon});\n'
    return f"[out:json][timeout:60];(\n{body});out center;"


def overpass_query(ql):
    last_err = None
    for mirror in OVERPASS_MIRRORS:
        for attempt in range(3):
            try:
                data = urllib.parse.urlencode({"data": ql}).encode()
                req = urllib.request.Request(mirror, data=data, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=90) as r:
                    return json.load(r)
            except Exception as e:
                last_err = e
                time.sleep(3)
    print(f"  overpass failed all mirrors: {last_err}", file=sys.stderr)
    return None


def has_website(tags):
    for k in ("website", "contact:website", "url"):
        if tags.get(k):
            return True
    return False


def name_of(tags):
    return tags.get("name", "(unnamed)").strip() or "(unnamed)"


def fmt_phone(tags):
    p = tags.get("phone") or tags.get("contact:phone") or tags.get("tel") or ""
    return p.strip()


def fmt_email(tags):
    e = tags.get("email") or tags.get("contact:email") or ""
    return e.strip()


def addr_of(tags):
    parts = [tags.get(f"addr:{k}") for k in ("street", "housenumber", "city", "postcode")]
    return ", ".join([p for p in parts if p])


def hunt(category, area, radius, out_base, limit=None, lat=None, lon=None):
    print(f"\n=== HUNT: {category} near {area} ({radius}m) ===")
    if lat is None or lon is None:
        lat, lon, disp = geocode(area)
        if lat is None:
            print("  ! geocode failed; aborting this category", file=sys.stderr)
            return 0, 0, None
        print(f"  area center: {lat:.4f},{lon:.4f}  ({disp})")
    else:
        print(f"  area center: {lat:.4f},{lon:.4f}  ({area})")

    ql = build_overpass(_TAGS[category], radius, lat, lon)
    js = overpass_query(ql)
    if not js:
        return 0, 0, None

    seen = set()
    rows = []
    for el in js.get("elements", []):
        tags = el.get("tags", {})
        name = name_of(tags)
        key = (name.lower(), tags.get("shop"), tags.get("amenity"), tags.get("office"))
        if key in seen:
            continue
        seen.add(key)
        if has_website(tags):
            continue  # only prime leads (no website)
        if el.get("type") == "way":
            c = el.get("center", {})
            glat, glon = c.get("lat"), c.get("lon")
        else:
            glat, glon = el.get("lat"), el.get("lon")
        rows.append({
            "name": name,
            "category": category,
            "type": tags.get("shop") or tags.get("amenity") or tags.get("office") or tags.get("tourism") or "",
            "phone": fmt_phone(tags),
            "email": fmt_email(tags),
            "address": addr_of(tags),
            "lat": glat, "lon": glon,
            "osm_id": el.get("id"),
        })
        if limit and len(rows) >= limit:
            break

    csv_path = out_base + ".csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["name","category","type","phone","email","address","lat","lon","osm_id"])
        w.writeheader()
        w.writerows(rows)
    print(f"  prime leads (no website): {len(rows)}  ->  {csv_path}")
    return len(rows), len(seen), csv_path


_TAGS = {
    "shop": "shop",
    "restaurant": "amenity=restaurant",
    "cafe": "amenity=cafe",
    "hair_salon": "shop=hairdresser",
    "barber": "shop=barber",
    "salon": "shop=beauty",
    "bakery": "shop=bakery",
    "butcher": "shop=butcher",
    "convenience": "shop=convenience",
    "clothing": "shop=clothes",
    "electronics": "shop=electronics",
    "hardware": "shop=hardware",
    "furniture": "shop=furniture",
    "photographer": "shop=photo",
    "fitness": "shop=fitness",
    "tailor": "shop=tailor",
    "car_repair": "shop=car_repair",
    "real_estate": "office=estate_agent",
    "accountant": "office=accountant",
    "lawyer": "office=lawyer",
    "travel": "office=travel_agent",
    "dentist": "amenity=dentist",
    "pharmacy": "amenity=pharmacy",
    "fuel": "amenity=fuel",
    "hotel": "tourism=hotel",
    "guest_house": "tourism=guest_house",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--category", required=True, choices=list(_TAGS.keys()))
    ap.add_argument("--area", required=True)
    ap.add_argument("--radius", type=int, default=3000)
    ap.add_argument("--out", required=True, help="base name -> <out>.csv")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    n, total, _ = hunt(a.category, a.area, a.radius, a.out, a.limit or None)
    print(f"DONE category={a.category} prime={n} scanned={total}")


if __name__ == "__main__":
    main()
