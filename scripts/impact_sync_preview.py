"""Read-only reconciliation of the six primary USD Impact feeds.
No POST, PATCH, DELETE or database mutation is implemented.
"""
import base64
import collections
import json
import math
import os
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

FEEDS = [
    ("34536", "Chefman", "chefman"),
    ("32698", "DOWAN LLC", "dowan"),
    ("33598", "Innova Electronics", "innova"),
    ("6016", "Martinic Audio", "martinic"),
    ("36142", "ProtoArc", "protoarc"),
    ("33784", "Sidi", "sidi"),
]
# Domains seen in this account's provided Impact affiliate links and known Impact tracking links.
TRACKING_DOMAINS = ("pxf.io", "sjv.io", "evyy.net", "impact.com", "impactradius.com",
                    "7eer.net")
PAGE_SIZE = 500

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

OPENER = build_opener(NoRedirect())

def clean(value):
    if value is None or isinstance(value, (dict, list, bool)):
        return ""
    return str(value).strip()

def compact(value):
    return re.sub(r"[^a-z0-9]", "", clean(value).lower())

def brand_key(row):
    for field in ("merchant", "brand", "Manufacturer", "CampaignName"):
        s = compact(row.get(field))
        for _, _, key in FEEDS:
            if key in s:
                return key
    return ""

def is_impact(value):
    return compact(value) in {"impact", "impactcom", "impactradius"}

def host(value):
    try:
        p = urlsplit(clean(value))
        if p.scheme.lower() not in ("https", "http") or not p.hostname or p.username or p.password:
            return ""
        if p.port not in (None, 80, 443):
            return ""
        return p.hostname.lower().rstrip(".")
    except ValueError:
        return ""

def is_tracking(value):
    h = host(value)
    return any(h == d or h.endswith("." + d) for d in TRACKING_DOMAINS)

def stock(value):
    v = compact(value)
    if v in {"instock", "available", "in", "true", "yes", "1"}:
        return "in-stock"
    if v in {"outofstock", "unavailable", "soldout", "discontinued", "notavailable", "false", "no", "0"}:
        return "out-of-stock"
    return "other/unknown"

def price_number(value):
    try:
        n = float(clean(value).replace("$", "").replace(",", ""))
        return n if math.isfinite(n) and n >= 0 else None
    except (TypeError, ValueError):
        return None

def get(url, headers, label):
    # Never print request URLs, response bodies, credentials or exception messages.
    for attempt in range(3):
        try:
            with OPENER.open(Request(url, headers=headers, method="GET"), timeout=75) as resp:
                return json.load(resp), dict(resp.headers)
        except HTTPError as exc:
            if exc.code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(3 * (attempt + 1))
                continue
            raise RuntimeError(f"{label}: HTTP {exc.code}") from None
        except (URLError, TimeoutError, ValueError):
            if attempt < 2:
                time.sleep(3 * (attempt + 1))
                continue
            raise RuntimeError(f"{label}: request or JSON failure") from None

def load_impact(sid, token, catalog):
    path = "https://api.impact.com/Mediapartners/" + quote(sid, safe="") + "/Catalogs/" + catalog + "/Items"
    headers = {"Accept":"application/json", "Authorization":"Basic " + base64.b64encode((sid+":"+token).encode()).decode()}
    total = None
    items = []
    seen = set()
    for page in range(1, 401):
        payload, _ = get(path + "?" + urlencode({"PageSize": PAGE_SIZE, "Page":page}), headers, f"Catalog {catalog} page {page}")
        if not isinstance(payload, dict) or not isinstance(payload.get("Items"), list):
            raise RuntimeError(f"Catalog {catalog}: missing Items list")
        try:
            report_total = int(payload["@total"])
            report_page = int(payload["@page"])
            pages = int(payload["@numpages"])
        except (KeyError, ValueError, TypeError):
            raise RuntimeError(f"Catalog {catalog}: missing pagination metadata") from None
        if report_page != page or report_total < 0 or pages > 400:
            raise RuntimeError(f"Catalog {catalog}: invalid pagination metadata")
        if total is None:
            total = report_total
        if total != report_total:
            raise RuntimeError(f"Catalog {catalog}: item count changed during preview")
        rows = payload["Items"]
        if not rows and total:
            raise RuntimeError(f"Catalog {catalog}: unexpected empty page")
        for row in rows:
            if not isinstance(row, dict):
                raise RuntimeError(f"Catalog {catalog}: invalid row")
            cid = clean(row.get("CatalogItemId"))
            if cid:
                if cid in seen:
                    raise RuntimeError(f"Catalog {catalog}: repeated item ID during pagination")
                seen.add(cid)
            if clean(row.get("CatalogId")) not in ("", catalog):
                raise RuntimeError(f"Catalog {catalog}: unexpected catalog ID")
            items.append(row)
        if page >= pages:
            if len(items) != total or payload.get("@nextpageuri"):
                raise RuntimeError(f"Catalog {catalog}: incomplete pagination")
            print(f"  Retrieved all {len(items):,} source rows ({page} pages).", flush=True)
            return items
    raise RuntimeError(f"Catalog {catalog}: pagination safety limit reached")

def load_database(url, key):
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
        raise RuntimeError("Supabase URL is invalid")
    headers = {"Accept":"application/json", "apikey":key, "Prefer":"count=exact"}
    if key.startswith("eyJ"):
        headers["Authorization"] = "Bearer " + key
    fields = "network,external_id,merchant,brand,sku,title,currency,is_active,availability,affiliate_url"
    data = []
    expected = None
    seen = set()
    while len(data) < 100000:
        params = {"select":fields, "order":"network.asc,external_id.asc", "limit":"1000","offset":str(len(data))}
        rows, response_headers = get(url.rstrip("/") + "/rest/v1/products?" + urlencode(params), headers, "Supabase read")
        if not isinstance(rows, list):
            raise RuntimeError("Supabase returned an unexpected shape")
        content_range = next((v for k,v in response_headers.items() if k.lower()=="content-range"), "")
        try:
            total = int(content_range.rsplit("/",1)[1])
        except (IndexError, ValueError):
            raise RuntimeError("Supabase did not supply an exact row count") from None
        if expected is None:
            expected = total
        if expected != total:
            raise RuntimeError("Database row count changed during preview")
        for row in rows:
            identity = (clean(row.get("network")), clean(row.get("external_id")))
            if identity in seen:
                raise RuntimeError("Database pagination repeated an identity")
            seen.add(identity)
            data.append(row)
        if len(data) == expected:
            print(f"Database inventory: {len(data):,} rows across all networks.", flush=True)
            return data
        if len(data) > expected or not rows:
            raise RuntimeError("Database inventory incomplete")
    raise RuntimeError("Database row limit reached")

def plan(feed, rows, db):
    catalog, merchant, key = feed
    existing = [r for r in db if brand_key(r) == key]
    networks = collections.Counter(clean(r.get("network")) or "(blank)" for r in existing)
    # Match within the same brand and USD, and retain the old primary key if matched.
    # Other networks are flagged rather than overwritten.
    by_id = collections.defaultdict(list)
    by_title = collections.defaultdict(list)
    for r in existing:
        if clean(r.get("currency")).upper() not in ("", "USD"):
            continue
        for ident in {clean(r.get("external_id")),clean(r.get("sku"))} - {""}:
            by_id[ident].append(r)
        t = compact(r.get("title"))
        if t:
            by_title[t].append(r)
    all_primary = {(clean(r.get("network")),clean(r.get("external_id"))):r for r in db}
    c = collections.Counter()
    tracking_hosts = collections.Counter()
    unknown_hosts = collections.Counter()
    matched = set()
    source_ids = set()
    proposed_ids = set()
    for row in rows:
        item_id = clean(row.get("CatalogItemId"))
        impact_id = clean(row.get("Id"))
        title = clean(row.get("Name"))
        currency = clean(row.get("Currency")).upper()
        url = clean(row.get("Url"))
        image = clean(row.get("ImageUrl"))
        availability = stock(row.get("StockAvailability"))
        c["source"] += 1
        c[availability] += 1
        if not item_id or not title or currency != "USD" or price_number(row.get("CurrentPrice")) is None:
            c["invalid required fields"] += 1
            continue
        source_ids.update(x for x in (item_id, impact_id) if x)
        if host(url):
            tracking_hosts[host(url)] += 1
        if not is_tracking(url):
            if host(url):
                unknown_hosts[host(url)] += 1
            c["unverified tracking URL"] += 1
            continue
        if not host(image) or not image.lower().startswith("https://"):
            c["image missing/non-HTTPS"] += 1
        # Exact match only: catalog item ID or Impact's namespaced product ID.
        identity_matches = {}
        for ident in {item_id, impact_id} - {""}:
            for r in by_id.get(ident, ()):
                identity_matches[(clean(r.get("network")),clean(r.get("external_id")))] = r
        if len(identity_matches) > 1:
            c["ambiguous existing identities"] += 1
            continue
        if identity_matches:
            primary, old = next(iter(identity_matches.items()))
            if not is_impact(primary[0]):
                c["other network exact match (held)"] += 1
                continue
            if primary in matched:
                c["existing identity matched twice"] += 1
                continue
            matched.add(primary)
            c["existing Impact rows matched"] += 1
            if availability == "out-of-stock":
                if old.get("is_active") is True:
                    c["matched active, now out of stock"] += 1
                else:
                    c["matched inactive, out of stock"] += 1
            elif availability == "in-stock":
                c["matched in-stock updates"] += 1
            else:
                c["matched stock unknown (held)"] += 1
            continue
        proposed = ("Impact", f"product_{catalog}_{item_id}")
        if proposed in all_primary or proposed in proposed_ids:
            c["new ID collision (held)"] += 1
            continue
        proposed_ids.add(proposed)
        if any(not is_impact(r.get("network")) for r in by_title.get(compact(title), [])):
            c["possible other-network title overlap (held)"] += 1
            continue
        if availability == "in-stock":
            c["new in-stock candidates"] += 1
        elif availability == "out-of-stock":
            c["new out-of-stock (not displayed)"] += 1
        else:
            c["new stock unknown (held)"] += 1
    for r in existing:
        if is_impact(r.get("network")) and clean(r.get("currency")).upper() in ("","USD") and r.get("is_active") is True:
            if not {clean(r.get("external_id")),clean(r.get("sku"))} & source_ids:
                c["active Impact rows absent from current feed (held)"] += 1
    print("  Existing brand inventory across all networks:", len(existing), "| active:", sum(r.get("is_active") is True for r in existing))
    for name, count in networks.most_common():
        # Network labels are database metadata; avoid printing anything resembling a secret or URL.
        safe_name = name if re.fullmatch(r"[A-Za-z0-9 ._-]{1,40}", name) else "(other label)"
        print("   ",safe_name,":",count)
    print("  Link hosts (no full URLs):")
    for h, count in tracking_hosts.most_common(8):
        # Only print known tracking hosts. Non-matching domains are counted, not exposed.
        if is_tracking("https://"+h):
            print("   ",h,":",count)
    if unknown_hosts:
        print("    Other host records:",sum(unknown_hosts.values()),"| distinct hosts:",len(unknown_hosts))
    for label in ("source","in-stock","out-of-stock","other/unknown","existing Impact rows matched",
                  "matched in-stock updates","matched active, now out of stock","matched inactive, out of stock",
                  "matched stock unknown (held)","new in-stock candidates","new out-of-stock (not displayed)",
                  "new stock unknown (held)","invalid required fields","unverified tracking URL","image missing/non-HTTPS",
                  "other network exact match (held)","possible other-network title overlap (held)","ambiguous existing identities",
                  "existing identity matched twice","new ID collision (held)","active Impact rows absent from current feed (held)"):
        print(f"  {label}: {c[label]:,}")
    return c

def main():
    env = {k:os.environ.get(k,"").strip() for k in ("IMPACT_ACCOUNT_SID","IMPACT_AUTH_TOKEN","SUPABASE_URL","SUPABASE_SECRET_KEY")}
    if not all(env.values()):
        raise RuntimeError("Missing existing Actions secret(s)")
    print("=== IMPACT FULL-CATALOG SYNC PREVIEW (READ ONLY) ===",flush=True)
    db = load_database(env["SUPABASE_URL"],env["SUPABASE_SECRET_KEY"])
    totals = collections.Counter()
    for feed in FEEDS:
        catalog, merchant, _ = feed
        print(f"\n{merchant} | catalog {catalog}",flush=True)
        rows = load_impact(env["IMPACT_ACCOUNT_SID"], env["IMPACT_AUTH_TOKEN"], catalog)
        totals.update(plan(feed, rows, db))
    print("\n=== SYNC PREVIEW TOTALS ===")
    for k,v in sorted(totals.items()):
        print(f"{k}: {v:,}")
    print("READ ONLY: no database writes, product deletions, or changes to the existing daily importer.")
    print("Review held records and duplicate risks before enabling writes.")

if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        print("PREVIEW STOPPED:", str(exc), file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print("PREVIEW STOPPED: unexpected", type(exc).__name__, "- no database writes performed.",file=sys.stderr)
        sys.exit(1)
