"""Read-only Impact FTP audit. No database writes, catalog uploads, or publication."""
import collections
import csv
import ftplib
import gzip
import io
import json
import os
import re
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

# Audit one primary feed per retailer. MFI/Sidi are inventory-only in this run;
# regional variants, repeated paths and ProtoArc specialty feeds are not additive.
# label, catalog id, storefront slug, merchant aliases
FEEDS = [
    ("Simply Wholesale AU", "38460", "simply-wholesale-au", ("simplywholesale",)),
    ("WeiliandaHome", "36078", "weilianda-home", ("weilianda",)),
    ("Lenovo India", "4639", "lenovo-india", ("lenovoindia",)),
    ("EN Store", "35729", "en-store", ("enstore",)),
    ("Macrosoft", "26699", "macrosoft", ("macrosoft",)),
    ("Sports Research", "39026", "sports-research", ("sportsresearch",)),
    ("Philips Home Access", "33668", "philips-home-access", ("philipshomeaccess",)),
    ("G-PLUS Auto", "38656", "gplus-auto", ("gplus",)),
    ("BrandsMart USA", "37630", "brandsmart", ("brandsmart",)),
    ("Pioneer AV", "38482", "pioneer-av", ("pioneerav",)),
    ("Shenzhen Wintech", "38135", "wintech", ("shenzhenwintech", "dymesty")),
    ("Vitality Cycles", "32587", "vitality-cycles", ("vitalitycycles",)),
    ("Lasko", "37601", "lasko", ("lasko",)),
    ("Dreame Norway", "37202", "dreame-norway", ("dreamenorway", "dreamenorge")),
    ("Tami Tami", "39090", "tami-tami", ("tamitami",)),
    ("Chefman", "34536", "chefman", ("chefman",)),
    ("DOWAN", "32698", "dowan", ("dowan","dowanllc",)),
    ("Innova", "33598", "innova", ("innova","innovaauto","innovaelectronics",)),
    ("Martinic Audio", "6016", "martinic", ("martinic",)),
    ("ProtoArc", "36142", "protoarc", ("protoarc",)),
    ("MFI Medical", "18066", "mfi-medical", ("mfimedical",)),
    ("Sidi US", "33784", "sidi", ("sidi",)),
]
TRACKING_SUFFIXES = ("pxf.io", "sjv.io", "evyy.net", "onepath.io", "zlvv.net",
                     "impact.com", "impactradius.com", "7eer.net")
SKIP = {"18066", "33784"}
MAX_DB_ROWS = 500_000  # Current-scale safety cap; not a 20M-row production importer.
MAX_FEED_ROWS = 300_000
MAX_COMPRESSED = 160 * 1024 * 1024
MAX_EXPANDED = 1024 * 1024 * 1024
PAGE_SIZE = 1000
csv.field_size_limit(2 * 1024 * 1024)

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kw):
        return None

OPENER = build_opener(NoRedirect())

def clean(v):
    return str(v or "").strip()

def compact(v):
    return re.sub(r"[^a-z0-9]", "", clean(v).lower())

def https_host(v):
    try:
        p = urlsplit(clean(v))
        return (p.hostname or "").lower() if p.scheme == "https" and not p.username and not p.password and p.port in (None,443) else ""
    except ValueError:
        return ""

def safe_ftp_path(path):
    return (
        path == "/catalogs_info_file.xml" or
        bool(re.fullmatch(r"/[A-Za-z0-9_(). -]+/[A-Za-z0-9_(). -]+_IR\.txt\.gz",path))
        and all(s not in (".", "..") for s in path.split("/"))
    )

def download(path, dest, max_bytes):
    if not safe_ftp_path(path):
        raise RuntimeError("Unsupported FTP path")
    for attempt in range(3):
        try:
            # Impact confirmed only plaintext FTP on port 21.
            with ftplib.FTP() as ftp:
                ftp.connect("products.impact.com", 21, timeout=90)
                ftp.login(os.environ["IMPACT_FTP_USERNAME"], os.environ["IMPACT_FTP_PASSWORD"])
                ftp.set_pasv(True)
                size = 0
                with open(dest, "wb") as out:
                    def receive(chunk):
                        nonlocal size
                        size += len(chunk)
                        if size > max_bytes:
                            raise RuntimeError("FTP file exceeded size limit")
                        out.write(chunk)
                    ftp.retrbinary("RETR " + path, receive, blocksize=128*1024)
                if not size:
                    raise RuntimeError("Empty FTP file")
                return
        except ftplib.all_errors:
            if attempt == 2:
                raise RuntimeError("FTP download failed after three attempts") from None
            time.sleep(3 * (attempt+1))

def load_manifest(data):
    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise RuntimeError("Unexpected XML declaration")
    root = ET.fromstring(data)
    if root.tag != "catalogs":
        raise RuntimeError("Unexpected manifest format")
    catalogs = {}
    paths = {}
    for row in root.findall("catalog"):
        if row.findtext("format") != "IR":
            continue
        cid = clean(row.findtext("catalogId"))
        path = clean(row.findtext("location"))
        count = int(row.findtext("numRecords"))
        if not cid.isdigit() or not path.startswith("/") or count < 0:
            raise RuntimeError("Invalid manifest row")
        record = (path, count)
        if cid in catalogs and catalogs[cid] != record:
            raise RuntimeError("Conflicting catalog IDs")
        if path in paths and paths[path] != count:
            raise RuntimeError("Conflicting duplicate catalog paths")
        catalogs[cid] = record
        paths[path] = count
    if not catalogs:
        raise RuntimeError("No standardized catalogs available")
    print(f"Manifest: {len(catalogs)} catalog IDs | {len(paths)} distinct IR paths | {sum(paths.values()):,} raw source rows (includes regional/duplicate products).", flush=True)
    return catalogs

def db_get(base, key, params):
    headers = {"apikey":key, "Accept":"application/json"}
    if key.startswith("eyJ"):
        headers["Authorization"] = "Bearer " + key
    url = base + "/rest/v1/products?" + urlencode(params)
    for attempt in range(3):
        try:
            with OPENER.open(Request(url, headers=headers, method="GET"), timeout=60) as res:
                rows = json.load(res)
            if not isinstance(rows, list):
                raise RuntimeError("Unexpected database response")
            return rows
        except HTTPError as e:
            if e.code not in (429,500,502,503,504) or attempt == 2:
                raise RuntimeError(f"Database read HTTP {e.code}") from None
        except (URLError, TimeoutError, ValueError):
            if attempt == 2:
                raise RuntimeError("Database read failed") from None
        time.sleep(3 * (attempt+1))

def merchant_group(row):
    label = compact(row.get("merchant"))
    retailer = compact(row.get("shop_retailer"))
    exact = [cid for _,cid,slug,_ in FEEDS if retailer == compact(slug)]
    if exact:
        return exact[0]
    # Avoid guessing a retailer from the product's manufacturer or title.
    matches = [cid for _,cid,_,aliases in FEEDS
               if any(label == a or (len(a)>=7 and a in label) for a in aliases)]
    return matches[0] if len(matches)==1 else None

def inventory():
    base = os.environ["SUPABASE_URL"].strip().rstrip("/")
    p = urlsplit(base)
    if (p.scheme != "https" or p.hostname != "mjetwdjwucymmmrgzwcr.supabase.co"
            or p.path or p.query or p.fragment or p.username or p.password or p.port not in (None,443)):
        raise RuntimeError("Supabase project URL does not match the intended shop")
    key = os.environ["SUPABASE_SECRET_KEY"]
    identities = collections.defaultdict(lambda: collections.defaultdict(set))
    counts = collections.Counter()
    missing = collections.Counter()
    last = None
    total = 0
    visible = 0
    while True:
        params = {"select":"id,merchant,shop_retailer,sku,external_id,currency,is_active,shop_blocked",
                  "order":"id.asc","limit":str(PAGE_SIZE)}
        if last is not None:
            params["id"] = "gt." + last
        page = db_get(base, key, params)
        if not page:
            break
        for row in page:
            row_id = clean(row.get("id"))
            if not row_id or row_id == last:
                raise RuntimeError("Missing or repeated database row ID")
            last = row_id
            total += 1
            visible += row.get("is_active") is True and row.get("shop_blocked") is False
            if total > MAX_DB_ROWS:
                raise RuntimeError("Current-scale inventory audit exceeded its safety cap")
            cid = merchant_group(row)
            if cid is None:
                counts["unmapped"] += 1
                continue
            counts[cid] += 1
            if cid in SKIP:
                continue
            sku = clean(row.get("sku"))
            external = clean(row.get("external_id"))
            currency = clean(row.get("currency")).upper()
            if not sku:
                missing[cid] += 1
            for ident in {sku,external} - {""}:
                identities[cid][ident].add(currency)
        if total % 20000 == 0:
            print(f"Database inventory scanned: {total:,}", flush=True)
        if len(page) < PAGE_SIZE:
            # A lower server limit could otherwise silently truncate the scan.
            continue
    print(f"Database scanned: {total:,} records | {visible:,} visible | {counts['unmapped']:,} not mapped to the selected merchant labels.",flush=True)
    return identities,counts,missing

def price_ok(v):
    try:
        n = Decimal(clean(v))
        return n.is_finite() and n >= 0
    except InvalidOperation:
        return False

class BoundedRaw(io.RawIOBase):
    def __init__(self, stream):
        self.stream=stream
        self.read_bytes=0
    def readable(self):
        return True
    def readinto(self, b):
        data = self.stream.read(len(b))
        self.read_bytes += len(data)
        if self.read_bytes > MAX_EXPANDED:
            raise RuntimeError("Expanded feed exceeds safety limit")
        b[:len(data)] = data
        return len(data)

def audit_feed(path, cid, existing):
    stats = collections.Counter()
    currencies = collections.Counter()
    seen = collections.Counter()
    possible = set()
    with gzip.open(path,"rb") as raw:
        with io.TextIOWrapper(io.BufferedReader(BoundedRaw(raw)), encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f,delimiter="\t",strict=True)
            required = {"Unique Merchant SKU","Product Name","Product URL","Image URL","Current Price","Stock Availability","Currency"}
            if not required.issubset(reader.fieldnames or []) or len(set(reader.fieldnames or [])) != len(reader.fieldnames or []):
                raise RuntimeError("Missing or duplicated standardized feed columns")
            for row in reader:
                stats["source rows"] += 1
                if stats["source rows"] > MAX_FEED_ROWS:
                    raise RuntimeError("Feed exceeds safety row limit")
                if None in row or any(row[x] is None for x in required):
                    stats["malformed rows"] += 1
                    continue
                sku = clean(row["Unique Merchant SKU"])
                cur = clean(row["Currency"]).upper()
                currencies[cur if re.fullmatch("[A-Z]{3}",cur) else "unknown"] += 1
                if not sku or not re.fullmatch("[A-Z]{3}",cur):
                    stats["missing SKU/currency"] += 1
                    continue
                k = (sku,cur)
                seen[k] += 1
                matched = set()
                for ident in {sku, "product_"+cid+"_"+sku}:
                    matched.update(existing.get(ident,()))
                if cur in matched:
                    stats["matches existing SKU and currency"] += 1
                    continue
                if matched:
                    stats["SKU found in different/unknown currency (held)"] += 1
                    continue
                stock = compact(row["Stock Availability"])
                if stock not in {"y","yes","true","1","instock","available"}:
                    stats["not explicitly in stock"] += 1
                    continue
                if not clean(row["Product Name"]) or not price_ok(row["Current Price"]):
                    stats["invalid title/price"] += 1
                    continue
                host = https_host(row["Product URL"])
                if not any(host.endswith("."+suffix) or host==suffix for suffix in TRACKING_SUFFIXES):
                    stats["tracking URL requires review"] += 1
                    continue
                if not https_host(row["Image URL"]):
                    stats["missing HTTPS image"] += 1
                    continue
                possible.add(k)
    repeated = {k for k,n in seen.items() if n>1}
    stats["repeated SKU/currency identities held"] = len(repeated)
    stats["potential new in-stock SKU/currency candidates"] = len(possible-repeated)
    return stats,currencies

def main():
    for k in ("IMPACT_FTP_USERNAME","IMPACT_FTP_PASSWORD","SUPABASE_URL","SUPABASE_SECRET_KEY"):
        if not os.environ.get(k):
            raise RuntimeError("Missing required repository secret: "+k)
    print("=== IMPACT FTP EXPANSION AUDIT (READ ONLY) ===",flush=True)
    print("Plain FTP on port 21: scoped catalog credentials and transfers are not encrypted in transit.",flush=True)
    total = 0
    errors = 0
    with tempfile.TemporaryDirectory(prefix="zoe-ftp-audit-") as folder:
        manifestfile = os.path.join(folder,"manifest.xml")
        download("/catalogs_info_file.xml",manifestfile,2*1024*1024)
        with open(manifestfile,"rb") as f:
            manifest = load_manifest(f.read())
        existing,counts,missing = inventory()
        for label,cid,_,_ in FEEDS:
            print(f"\n{label} | catalog {cid} | database records {counts[cid]:,}",flush=True)
            if cid not in manifest:
                # One currently known identical Weilianda path has two IDs.
                if cid=="36078" and "36079" in manifest:
                    source=manifest["36079"]
                else:
                    print("Not listed in current FTP manifest; held.",flush=True)
                    continue
            else:
                source=manifest[cid]
            path,expected=source
            print(f"  Manifest rows: {expected:,}",flush=True)
            if cid in SKIP:
                print("  Inventory only: existing large catalog is not downloaded in this expansion audit.")
                continue
            local = os.path.join(folder,"feed.gz")
            try:
                download(path,local,MAX_COMPRESSED)
                stats,currencies = audit_feed(local,cid,existing[cid])
                for k,v in sorted(stats.items()):
                    print(f"  {k}: {v:,}")
                print("  Currencies: "+", ".join(f"{k}={v:,}" for k,v in sorted(currencies.items())))
                print(f"  Existing rows without SKU: {missing[cid]:,}")
                if stats["source rows"] != expected or stats["malformed rows"]:
                    print("  Feed count/format differs from manifest; estimates held.")
                    errors+=1
                elif missing[cid]:
                    print("  Candidate count held: existing rows without SKU require identity review.")
                else:
                    total+=stats["potential new in-stock SKU/currency candidates"]
            except (RuntimeError, OSError, EOFError, ValueError, csv.Error):
                errors+=1
                print("  Feed held: download or validation failed (details suppressed).")
            finally:
                if os.path.exists(local):
                    os.remove(local)
            sys.stdout.flush()
    print(f"\nPotential new in-stock candidates across completed primary feeds: {total:,}")
    print(f"Feed failures or count mismatches: {errors}")
    print("Candidates are not confirmed net-new listings. Merchant identity, product type, affiliate destination, region, eligibility, and department must be reviewed before writing.")
    print("READ ONLY: no database writes, no product publication, no changes to current daily sync.")
    return 1 if errors else 0

if __name__=="__main__":
    try:
        sys.exit(main())
    except (RuntimeError, OSError, ValueError, ET.ParseError, KeyError):
        print("Audit stopped safely; check configured secrets, connectivity and supported feed formats. No database writes.",flush=True)
        sys.exit(1)
