"""One-time import of the merchant-provided standardized Weilianda Home snapshot.
The repository contains only encrypted normalized product data, not the raw feed.
Uses the existing owner-added catalog encryption secret.
"""
import collections
import gzip
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit, parse_qs

from cryptography.fernet import Fernet
import sync_impact_products as live
from impact_sync_preview import clean, compact, host, is_impact, price_number

# Merchant-scoped snapshot identifier; the numeric Impact catalog ID was not supplied.
CATALOG="weilianda_home"
MERCHANT="Weilianda Home"
MIN_ROWS=5600
MAX_ROWS=5600
EXPECTED_HOST="weiliandahome.pxf.io"
DATA=Path(__file__).resolve().parents[1]/"catalogs"/"weilianda-home-snapshot.enc"

def folder():
    root=Path(os.environ["RUNNER_TEMP"])/"zoe-weiliandahome-import"
    root.mkdir(mode=0o700,exist_ok=True)
    root.chmod(0o700)
    return root

def values():
    v={k:os.environ.get(k,"").strip() for k in ("SUPABASE_URL","SUPABASE_SECRET_KEY")}
    if not all(v.values()):
        raise RuntimeError("Missing existing Supabase secret(s)")
    url=urlsplit(v["SUPABASE_URL"])
    if url.scheme!="https" or not url.hostname or url.username or url.password or url.query or url.fragment:
        raise RuntimeError("Invalid Supabase URL")
    return v

def weiliandahome_merchant(row):
    return compact(row.get("merchant")) in {"weiliandahome","weilianda"}

def merchant_link_ok(p):
    try:
        url=urlsplit(p["affiliate_url"])
        target=urlsplit(parse_qs(url.query).get("u",[""])[0])
        return (target.scheme=="https" and host(target.geturl())=="weiliandahome.com"
                and target.path.startswith("/products/"))
    except (ValueError,KeyError,TypeError):
        return False

def read_payload():
    key=os.environ.get("BRANDSMART_IMPORT_KEY","").strip()
    if not key:
        raise RuntimeError("The existing BRANDSMART_IMPORT_KEY repository secret is required")
    payload=json.loads(gzip.decompress(Fernet(key.encode()).decrypt(DATA.read_bytes())))
    if payload.get("snapshot_id")!=CATALOG or payload.get("currency")!="USD" or payload.get("market")!="US" or not isinstance(payload.get("products"),list):
        raise RuntimeError("Unexpected catalog payload")
    rows=payload["products"]
    if not MIN_ROWS<=len(rows)<=MAX_ROWS:
        raise RuntimeError("Catalog row count outside verified safety limits")
    seen=set()
    for p in rows:
        if set(p)!=set(live.COLS):
            raise RuntimeError("Unexpected product columns")
        sku=clean(p.get("sku"))
        pk=live.primary(p)
        if (not sku or pk!=("Impact","product_"+CATALOG+"_"+sku) or pk in seen
            or p.get("merchant")!=MERCHANT or p.get("currency")!="USD"
            or not clean(p.get("brand"))
            or p.get("category") not in {'Kitchen & Dining', 'Home & Garden', 'Arts, Music & Hobbies', 'Electronics & Technology', 'Tools & Home Improvement'}
            or p.get("subcategory") not in {'Lighting', 'Sofas, loveseats and sectionals', 'Acoustic wall panels', 'Mini refrigerators', 'Wine coolers', 'Entertainment centers and TV stands', 'Tablet and device accessories', 'Popcorn makers', 'Chairs and accent seating', 'Recliners', 'Cabinets, carts and storage', 'Massage recliners', 'Kitchen cabinets', 'Indoor games and game tables', 'Home theater seating', 'Barware accessories', 'Theater seating accessories'}
            or not clean(p.get("title")) or price_number(p.get("price")) is None or price_number(p.get("price"))<=0
            or host(p.get("affiliate_url"))!=EXPECTED_HOST
            or not clean(p.get("affiliate_url")).startswith("https://")
            or p.get("product_url")!=p.get("affiliate_url") or not merchant_link_ok(p)
            or not host(p.get("image_url")) or not clean(p.get("image_url")).startswith("https://")
            or p.get("is_active") is not True or p.get("availability")!="InStock"):
            raise RuntimeError("Catalog product validation failed")
        seen.add(pk)
    print("Validated supplied snapshot:",len(rows),"products.",flush=True)
    return rows

def plan(rows,db):
    all_primary={live.primary(r):r for r in db}
    existing=[r for r in db if weiliandahome_merchant(r) and clean(r.get("currency")).upper()=="USD"]
    index=collections.defaultdict(dict)
    for r in existing:
        for ident in live.ids(r):
            index[ident][live.primary(r)]=r
    planned={}
    counts=collections.Counter()
    used=set()
    # Each previously imported row must resolve to at most one supplied SKU.
    reverse=collections.defaultdict(set)
    found_by_sku={}
    for p in rows:
        sku=p["sku"]
        found={}
        for ident in {sku,p["external_id"]}:
            found.update(index.get(ident,{}))
        found_by_sku[sku]=found
        for k in found: reverse[k].add(sku)
    for p in rows:
        sku=p["sku"]
        match=found_by_sku[sku]
        if len(match)>1 or any(len(reverse[k])>1 for k in match):
            counts["ambiguous identities held"]+=1
            continue
        product=dict(p)
        if match:
            key,old=next(iter(match.items()))
            if not is_impact(key[0]):
                counts["other-network matches held"]+=1
                continue
            if old.get("is_active") is not True:
                counts["previously inactive records held"]+=1
                continue
            product["network"],product["external_id"]=key
            product["rating"]=old.get("rating")
            product["review_count"]=old.get("review_count")
            if live.matches(old,product):
                counts["unchanged"]+=1
                used.add(key)
                continue
            counts["updated existing"]+=1
        else:
            key=live.primary(product)
            if key in all_primary:
                counts["new key collision held"]+=1
                continue
            counts["new products"]+=1
        if key in used:
            raise RuntimeError("Plan repeats a database identity")
        used.add(key)
        planned[key]=product
    print("Existing Weilianda Home USD rows:",len(existing))
    for k,v in sorted(counts.items()): print(f"{k}: {v:,}")
    print("Rows to write:",len(planned),flush=True)
    return planned

def prepare(v,root):
    rows=read_payload()
    db=live.database_snapshot(v["SUPABASE_URL"],v["SUPABASE_SECRET_KEY"])
    print("Database rows before import:",len(db),flush=True)
    writes=plan(rows,db)
    old_keys={live.primary(r) for r in db}
    projected=len(db)+sum(k not in old_keys for k in writes)
    print("Projected total database rows:",projected,flush=True)
    if projected>=100000:
        raise RuntimeError("Projected row count exceeds existing snapshot safety limit; upgrade sync first")
    if os.environ.get("SYNC_MODE")=="preview":
        print("PREVIEW ONLY. No writes.")
        return
    if os.environ.get("SYNC_MODE")!="sync":
        raise RuntimeError("Invalid write mode")
    snap=live.snapshot_hash(db)
    plan_payload={"version":1,"snapshot_hash":snap,"products":list(writes.values())}
    backup={"format":"zoe-impact-backup-v1","products":db,"affected_keys":[list(k) for k in writes],"snapshot_sha256":snap}
    compressed=gzip.compress(live.canonical_json(backup),compresslevel=6)
    encryption=live.cipher(v["SUPABASE_SECRET_KEY"])
    encrypted=encryption.encrypt(compressed)
    if encryption.decrypt(encrypted)!=compressed:
        raise RuntimeError("Backup verification failed")
    live.save_private(root/"products-before.enc",encrypted)
    live.save_private(root/"plan.json",live.canonical_json(plan_payload))
    print("Encrypted backup verified. No writes yet.",flush=True)

def apply(v,root):
    # Reuse the same previously verified production write-and-verify mechanism.
    original=live.brand_key
    live.brand_key=lambda r: "weiliandahome" if weiliandahome_merchant(r) and clean(r.get("currency")).upper()=="USD" else original(r)
    live.FEEDS=list(live.FEEDS)+[(CATALOG,MERCHANT,"weiliandahome")]
    live.apply(v,root)

if __name__=="__main__":
    try:
        if len(sys.argv)!=2 or sys.argv[1] not in ("prepare","apply"):
            raise RuntimeError("Expected prepare or apply")
        v=values(); root=folder()
        (prepare if sys.argv[1]=="prepare" else apply)(v,root)
    except RuntimeError as exc:
        print("IMPORT STOPPED:",str(exc),file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print("IMPORT STOPPED:",type(exc).__name__,"- check backup and run details; no credentials logged.",file=sys.stderr)
        sys.exit(1)
