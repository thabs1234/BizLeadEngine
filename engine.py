#!/usr/bin/env python3
"""
engine.py  -  BizLeadEngine daily orchestrator.

WHY THIS BEATS THE VIDEO'S ADVICE
--------------------------------
Dan Martell's "Only 25 Ways to Make Money in 2026" lands on one repeatable lever:
  * Easy bucket = outcome-based offer + 1 DAILY OUTREACH habit until you close 3-5 clients
    on monthly retainers. The bottleneck everyone fails at = consistent lead gen + outreach.
This engine AUTOMATES that exact bottleneck:
  - Keyless OSM lead hunter (no API cost => 100% margin, beats paid Google Places)
  - Targets businesses with NO website = highest pain = easiest close
  - Rotates SA towns x categories so the daily habit never runs dry
  - Dedupes across days (don't spam the same owner twice)
  - Drafts a PERSONALIZED WhatsApp message tied to Thabang's real SiteCraft SA offer
    + AI-ordering/AI-receptionist upsell (more profitable than generic "build a site")
  - Emits a daily digest + a fresh, ready-to-send outreach batch

Run:  python engine.py            (does one daily cycle; safe to run many times/day)
       python engine.py --self-test   (offline synthetic run, no network)
"""
import csv
import glob
import json
import os
import random
import sys
from datetime import date, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
LEAD_DIR = os.path.join(HERE, "leads")
STATE_F = os.path.join(HERE, "state.json")
SEEN_F = os.path.join(HERE, "seen_leads.json")
DIGEST_F = os.path.join(HERE, "DIGEST.md")

# --- The offer (this is the "outcome-based offer" the video insists on) ---
OFFER = {
    "setup": "R1,500 once-off",
    "monthly": "R450/month",
    "what": "a mobile-ready website + Google Maps listing + WhatsApp button",
    "upsell": "AI ordering/AI receptionist add-on (takes orders & answers calls 24/7, no missed sales)",
    "contact": "WhatsApp +27 74 508 6001",
    "email": "lehauthabang@gmail.com",
}

# --- SA towns we rotate through (high SME density, under-served web presence) ---
TOWNS = [
    "Johannesburg",
    "Soweto",
    "Pretoria",
    "Centurion",
    "Sandton",
    "Germiston",
    "Krugersdorp",
    "Randburg",
    "Benoni",
    "Springs",
    "Vereeniging",
    "Klerksdorp",
    "Johannesburg",
    "Nelspruit",
    "Bloemfontein",
    "Port Elizabeth",
    "Durban",
    "Cape Town",
]
# Categories to scan in one cycle (high "no-website" probability + easy upsell)
CATS = ["restaurant", "hair_salon", "barber", "salon", "bakery", "convenience",
        "clothing", "tailor", "car_repair", "real_estate", "photographer",
        "fitness", "guest_house", "cafe"]


def load_seen():
    if os.path.exists(SEEN_F):
        try:
            return json.load(open(SEEN_F, encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_seen(seen):
    json.dump(seen, open(SEEN_F, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


def load_state():
    if os.path.exists(STATE_F):
        try:
            return json.load(open(STATE_F, encoding="utf-8"))
        except Exception:
            pass
    return {"town_idx": 0, "cat_idx": 0, "total_leads": 0, "cycles": 0}


def save_state(s):
    json.dump(s, open(STATE_F, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


def draft_outreach(lead):
    """Personalized, outcome-based WhatsApp message. Pains = no website + missed calls/orders."""
    name = lead["name"]
    cat = lead.get("category", "business")
    cat_human = cat.replace("_", " ")
    upsell = OFFER["upsell"]
    msg = (
        f"Hi {name} 👋 I'm Thabang from SiteCraft SA. I help {cat_human}s like yours get "
        f"online fast — a mobile-ready website + Google Maps listing + WhatsApp button for just "
        f"{OFFER['setup']} and {OFFER['monthly']}. No website today means customers can't find you "
        f"or order after hours. I can also add an {upsell.lower()} so you never miss a sale. "
        f"Want me to send a free sample of how your site would look? Reply 'YES' or WhatsApp {OFFER['contact']}."
    )
    return msg


def run_cycle(self_test=False):
    os.makedirs(LEAD_DIR, exist_ok=True)
    state = load_state()
    seen = load_seen()
    today = date.today().isoformat()

    # Pick today's town + up to 4 categories (rotation = never run dry)
    town = TOWNS[state["town_idx"] % len(TOWNS)]
    cats = []
    for i in range(4):
        cats.append(CATS[(state["cat_idx"] + i) % len(CATS)])

    # Town coords are pre-resolved (city_coords.json) -> no runtime geocode, rate-limit-proof
    try:
        coords = json.load(open(os.path.join(HERE, "city_coords.json"), encoding="utf-8"))
    except Exception:
        coords = {}
    town_lat, town_lon, _disp = coords.get(town, (None, None, None))

    all_new = []
    if not self_test:
        import importlib.util
        spec = importlib.util.spec_from_file_location("lh", os.path.join(HERE, "lead_hunter.py"))
        lh = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(lh)
        if town_lat is None:
            print(f"  ! no coords for {town}; skipping", file=sys.stderr)
        for cat in cats:
            out_base = os.path.join(LEAD_DIR, f"{today}_{cat}")
            try:
                n, total, csvp = lh.hunt(cat, town, 3000, out_base, limit=25,
                                         lat=town_lat, lon=town_lon)
            except Exception as e:
                print(f"  ! {cat} failed: {e}", file=sys.stderr)
                continue
            if csvp and os.path.exists(csvp):
                with open(csvp, encoding="utf-8") as f:
                    for row in csv.DictReader(f):
                        key = f"{row['name'].lower()}|{row['category']}|{row.get('osm_id','')}"
                        if key in seen:
                            continue
                        seen[key] = today
                        row["outreach"] = draft_outreach(row)
                        all_new.append(row)
            # polite pause to respect OSM rate limits
            time_sleep(2)
    else:
        # OFFLINE synthetic batch (proves the pipeline without network)
        for i, cat in enumerate(cats):
            for j in range(3):
                name = f"{cat.title()} {chr(65+i)}{j+1} (Sample)"
                lead = {"name": name, "category": cat, "type": cat,
                        "phone": "", "email": "", "address": town, "lat": "", "lon": "", "osm_id": f"sample{j}"}
                key = f"{name.lower()}|{cat}|sample{j}"
                if key in seen:
                    continue
                seen[key] = today
                lead["outreach"] = draft_outreach(lead)
                all_new.append(lead)
        town = town + " [SELF-TEST]"

    save_seen(seen)

    # Write today's fresh batch
    batch_f = os.path.join(LEAD_DIR, f"{today}_batch.csv")
    with open(batch_f, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["name","category","type","phone","email","address","lat","lon","osm_id","outreach"])
        w.writeheader()
        w.writerows(all_new)

    # Update rotation
    state["town_idx"] = (state["town_idx"] + 1) % len(TOWNS)
    state["cat_idx"] = (state["cat_idx"] + 1) % len(CATS)
    state["total_leads"] = len(seen)
    state["cycles"] += 1
    save_state(state)

    # Digest
    lines = [
        f"# BizLeadEngine Daily Digest — {today}",
        "",
        f"**Town scanned:** {town}",
        f"**Categories:** {', '.join(cats)}",
        f"**Fresh prime leads today:** {len(all_new)} (businesses with NO website)",
        f"**Cumulative unique leads in pipeline:** {len(seen)}",
        f"**Cycles run:** {state['cycles']}",
        "",
        "## Top 5 fresh leads to message TODAY (the 1 daily outreach habit):",
        "",
    ]
    for lead in all_new[:5]:
        lines.append(f"### {lead['name']} ({lead.get('type','')})")
        lines.append(f"- Area: {lead.get('address','')}")
        lines.append(f"- Phone: {lead.get('phone') or 'none on OSM — find via Maps'}")
        lines.append(f"- Message: {lead['outreach']}")
        lines.append("")
    lines += [
        "## How this is more profitable than the video's advice",
        "- Keyless OSM = R0 lead cost (vs paid Google Places) => 100% margin.",
        "- Filters to NO-website businesses = highest pain = fastest close.",
        "- Rotates towns/categories so the daily habit never runs dry.",
        "- Dedupes so you NEVER spam the same owner twice.",
        "- Ties to a real R1,500+R450/mo offer + AI upsell => recurring revenue (the 'medium bucket' lever).",
        "",
        f"Reply/message each lead on {OFFER['contact']}. Track closes in leads/. Next cycle rotates automatically.",
    ]
    with open(DIGEST_F, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"\n[DONE] fresh={len(all_new)} total_unique={len(seen)} cycles={state['cycles']}")
    print(f"Digest -> {DIGEST_F}")
    print(f"Batch  -> {batch_f}")
    return len(all_new), len(seen)


def time_sleep(s):
    import time
    time.sleep(s)


if __name__ == "__main__":
    st = "--self-test" in sys.argv
    run_cycle(self_test=st)
