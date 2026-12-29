"""One-time insert-only Infinite Basics catalog import.
The source snapshot and pre-insert plan are encrypted with the existing
BRANDSMART_IMPORT_KEY. No existing product rows are updated or deleted.
"""
import collections
import gzip
import hashlib
import json
import os
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
from cryptography.fernet import Fernet
import impact_ftp_catalog_audit as audit
import impact_ftp_expand as expansion

MERCHANT="Infinite Basics"
NAMESPACE="infinite_basics"
DATA=Path(__file__).resolve().parents[1]/"catalogs"/"infinite-basics-snapshot.enc"
EXPECTED=1376
COLS={"network","external_id","merchant","title","description","category","subcategory","brand","image_url","product_url","affiliate_url","price","currency","availability","rating","review_count","sku","upc","is_active"}
DEPARTMENTS=set(expansion.DEPARTMENTS.values())|{"Travel"}

def canonical(data):
    return json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()

def root():
    p=Path(os.environ["RUNNER_TEMP"])/"zoe-infinite-basics"
    p.mkdir(mode=0o700,exist_ok=True)
    return p

def cipher():
    return Fernet(os.environ["BRANDSMART_IMPORT_KEY"].strip().encode())

def values():
    base=os.environ["SUPABASE_URL"].strip().rstrip("/")
    if base!="https://mjetwdjwucymmmrgzwcr.supabase.co":
        raise RuntimeError("Unexpected Supabase project URL")
    key=os.environ["SUPABASE_SECRET_KEY"].strip()
    if not key:raise RuntimeError("Missing Supabase secret")
    return base,key

def validate(p):
    try:
        price=Decimal(str(p.get("price")))
        host,destination,path=expansion.targets(p.get("affiliate_url"))
        return (set(p)==COLS and p["network"]=="Impact" and p["merchant"]==MERCHANT
                and expansion.SKU_RE.fullmatch(p["sku"])
                and p["external_id"]=="product_"+NAMESPACE+"_"+p["sku"]
                and p["currency"]=="USD" and p["availability"]=="InStock"
                and p["is_active"] is True and price.is_finite() and 0<price<=100000000
                and bool(p["title"]) and bool(p["brand"]) and bool(p["subcategory"])
                and p["category"] in DEPARTMENTS
                and host=="infinitebasics.pxf.io" and destination=="infinitebasics.com"
                and path.startswith("/products/")
                and p["product_url"]==p["affiliate_url"]
                and bool(audit.https_host(p["image_url"])))
    except (KeyError,ValueError,TypeError,InvalidOperation):return False

def payload():
    obj=json.loads(gzip.decompress(cipher().decrypt(DATA.read_bytes())))
    rows=obj.get("products")
    if obj.get("merchant")!=MERCHANT or obj.get("version")!=1 or not isinstance(rows,list) or len(rows)!=EXPECTED:
        raise RuntimeError("Snapshot identity or count mismatch")
    if not all(validate(p) for p in rows) or len({p["external_id"] for p in rows})!=len(rows):
        raise RuntimeError("Snapshot product validation failed")
    return rows

def scoped(base,key):
    rows=[]
    last=None
    while True:
        params={
            "select":"id,network,external_id,sku,merchant,currency,shop_retailer,is_active,shop_blocked",
            "or":"(merchant.ilike.*infinite*basics*,shop_retailer.eq.infinite-basics)",
            "order":"id.asc","limit":"1000",
        }
        if last is not None:params["id"]="gt."+last
        page=audit.db_get(base,key,params)
        if not page:break
        for r in page:
            rid=audit.clean(r.get("id"))
            if not rid or rid==last:raise RuntimeError("Repeated or absent inventory identifier")
            last=rid;rows.append(r)
            if len(rows)>25000:raise RuntimeError("Merchant-scoped inventory safety cap")
    return rows

def plan(rows,old):
    ids=set()
    for r in old:
        sku=audit.clean(r.get("sku"));external=audit.clean(r.get("external_id"))
        if not sku:raise RuntimeError("Existing merchant record without SKU; inspect before inserting")
        ids.update({sku,external})
    return [p for p in rows if p["sku"] not in ids and p["external_id"] not in ids]

def prepare(base,key):
    rows=payload()
    old=scoped(base,key)
    pending=plan(rows,old)
    if expansion.check_rows(base,key,pending):
        raise RuntimeError("New database key collision; inspect before inserting")
    print(f"Validated snapshot: {len(rows):,} products",flush=True)
    print(f"Existing Infinite Basics records: {len(old):,}")
    print(f"Existing or conflicting identities held: {len(rows)-len(pending):,}")
    print(f"New products planned: {len(pending):,}")
    for category,count in sorted(collections.Counter(p["category"] for p in pending).items()):
        print(f"  {category}: {count:,}")
    if os.environ.get("SNAPSHOT_MODE")=="preview":
        print("PREVIEW ONLY: no database writes.")
        return
    if os.environ.get("SNAPSHOT_MODE")!="import":
        raise RuntimeError("Invalid run mode")
    # Existing rows are untouched. Store a scoped backup and exact pending plan
    # encrypted before any write; upload this artifact before apply.
    obj={"merchant":MERCHANT,"version":1,"existing":old,"products":pending,
         "source_digest":hashlib.sha256(canonical(rows)).hexdigest()}
    raw=canonical(obj)
    encrypted=cipher().encrypt(gzip.compress(raw))
    if gzip.decompress(cipher().decrypt(encrypted))!=raw:
        raise RuntimeError("Encrypted backup verification failed")
    p=root()/"infinite-basics-insert-plan.enc"
    p.write_bytes(encrypted);p.chmod(0o600)
    print("Encrypted scoped backup and insert plan verified. No writes yet.",flush=True)

def apply(base,key):
    if os.environ.get("SNAPSHOT_MODE")!="import":raise RuntimeError("Import mode required")
    obj=json.loads(gzip.decompress(cipher().decrypt((root()/"infinite-basics-insert-plan.enc").read_bytes())))
    rows=payload()
    if obj.get("merchant")!=MERCHANT or obj.get("version")!=1 or obj.get("source_digest")!=hashlib.sha256(canonical(rows)).hexdigest():
        raise RuntimeError("Plan does not match validated source")
    current=scoped(base,key)
    if canonical(current)!=canonical(obj["existing"]) or canonical(plan(rows,current))!=canonical(obj["products"]):
        raise RuntimeError("Merchant inventory changed since preparation; rerun")
    pending=obj["products"]
    if not pending:
        print("No new products; no database writes.")
        return
    # Reuse the already installed insert-only, verified write implementation.
    expansion.apply(base,key,pending)
    print("=== INFINITE BASICS IMPORT COMPLETE ===",flush=True)

if __name__=="__main__":
    try:
        if len(sys.argv)!=2 or sys.argv[1] not in {"prepare","apply"}:
            raise RuntimeError("Expected prepare or apply")
        (prepare if sys.argv[1]=="prepare" else apply)(*values())
    except RuntimeError as exc:
        print("IMPORT STOPPED:",str(exc),flush=True)
        sys.exit(1)
    except Exception as exc:
        print("IMPORT STOPPED:",type(exc).__name__,"- inspect the run; prior insert batches may have committed.",flush=True)
        sys.exit(1)
