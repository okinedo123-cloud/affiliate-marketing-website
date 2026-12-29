"""One-time insert-only Only Natural Pet catalog import.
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

MERCHANT="Only Natural Pet"
NAMESPACE="only_natural_pet"
DATA=Path(__file__).resolve().parents[1]/"catalogs"/"only-natural-pet-snapshot.enc"
EXPECTED=6166
COLS={"network","external_id","merchant","title","description","category","subcategory","brand","image_url","product_url","affiliate_url","price","currency","availability","rating","review_count","sku","upc","is_active"}
DEPARTMENTS=set(expansion.DEPARTMENTS.values())|{"Travel"}

def canonical(data):
    return json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()

def root():
    p=Path(os.environ["RUNNER_TEMP"])/"zoe-only-natural-pet"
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

def valid_sku(sku):
    return isinstance(sku,str) and 0<len(sku)<=160 and all(ch.isalnum() or ch in "-_.:" for ch in sku)

def external_id(sku):
    # Stable ASCII key avoids quoting/encoding problems for non-ASCII place
    # names, while the merchant SKU is retained unmodified.
    return "product_only_natural_pet_"+hashlib.sha256(sku.encode("utf-8")).hexdigest()

def validate(p):
    try:
        price=Decimal(str(p.get("price")))
        host,destination,path=expansion.targets(p.get("affiliate_url"))
        return (set(p)==COLS and p["network"]=="Impact" and p["merchant"]==MERCHANT
                and valid_sku(p["sku"])
                and p["external_id"]==external_id(p["sku"])
                and p["currency"]=="USD" and p["availability"]=="InStock"
                and p["is_active"] is True and price.is_finite() and 0<price<=100000000
                and bool(p["title"]) and bool(p["brand"]) and bool(p["subcategory"])
                and p["category"]=="Pet Supplies" and bool(p["subcategory"])
                and host=="onlynaturalpet.sjv.io" and destination=="www.onlynaturalpet.com"
                and path.startswith("/products/") and len(path)>10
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

def scoped(base,key,verify=False):
    rows=[]
    last=None
    while True:
        params={
            "select":"id,network,external_id,sku,merchant,currency,shop_retailer,is_active,shop_blocked"+(",category,subcategory,shop_department" if verify else ""),
            "merchant":"eq.Only Natural Pet",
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
    print(f"Validated snapshot: {len(rows):,} products",flush=True)
    print(f"Existing Only Natural Pet records: {len(old):,}")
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
    p=root()/"only-natural-pet-insert-plan.enc"
    p.write_bytes(encrypted);p.chmod(0o600)
    print("Encrypted scoped backup and insert plan verified. No writes yet.",flush=True)

def verify_keys_free(base,key,products):
    # Bounded, exact-key lookups against the existing unique index.
    for batch in expansion.chunks(products,50):
        values="in.("+",".join('"'+p["external_id"]+'"' for p in batch)+")"
        found=audit.db_get(base,key,{"select":"external_id","network":"eq.Impact","external_id":values,"limit":"1000"})
        if found:
            raise RuntimeError("Planned product key already exists; rerun after reviewing inventory")

def insert_and_verify(base,key,products):
    print("Checking exact insert identities...",flush=True)
    verify_keys_free(base,key,products)
    from urllib.parse import urlencode
    submitted=0
    for batch in expansion.chunks(products,100):
        expansion.post(base,key,"/rest/v1/products?"+urlencode({"on_conflict":"network,external_id"}),batch,"resolution=ignore-duplicates,return=minimal")
        submitted+=len(batch)
        if submitted%1000==0 or submitted==len(products):
            print(f"Insert batches submitted: {submitted:,}/{len(products):,}",flush=True)
    # Read the merchant using its indexed exact label. This avoids hundreds of
    # individual post-insert lookups and verifies all planned identities.
    current=scoped(base,key,verify=True)
    by_key={(r["network"],r["external_id"]):r for r in current}
    visible=0
    mapped=collections.Counter()
    for p in products:
        row=by_key.get(("Impact",p["external_id"]))
        if not row or any(audit.clean(row.get(k))!=audit.clean(p[k]) for k in ("network","merchant","sku","currency","category","subcategory")):
            raise RuntimeError("Inserted record verification failed; inspect current records before retry")
        visible+=row["is_active"] is True and row["shop_blocked"] is False
        mapped[audit.clean(row.get("shop_department")) or "(unset)"]+=1
    print(f"Verified new records: {len(products):,} | visible: {visible:,}",flush=True)
    for k,n in sorted(mapped.items()):print(f"  Stored department {k}: {n:,}")
    if visible!=len(products) or mapped.get("pet",0)!=len(products):
        print("WARNING: Some inserted records were held or assigned outside Pet Supplies; inspect before changing visibility.",flush=True)

def refresh(base,key):
    # A count-cache timeout must not mark a correctly verified import failed.
    try:
        count=expansion.post(base,key,"/rest/v1/rpc/zoe_refresh_shop_facets",{})
        if not isinstance(count,int) or count<0:raise RuntimeError("Unexpected count response")
        print(f"Cached visible product count: {count:,}")
    except RuntimeError:
        print("WARNING: Cache refresh timed out or failed. Verified inserts are unaffected. Refresh counts in Supabase SQL Editor; do not reimport.",flush=True)

def apply(base,key):
    if os.environ.get("SNAPSHOT_MODE")!="import":raise RuntimeError("Import mode required")
    obj=json.loads(gzip.decompress(cipher().decrypt((root()/"only-natural-pet-insert-plan.enc").read_bytes())))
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
    insert_and_verify(base,key,pending)
    print("=== ONLY NATURAL PET IMPORT COMPLETE ===",flush=True)

if __name__=="__main__":
    try:
        if len(sys.argv)!=2 or sys.argv[1] not in {"prepare","apply","refresh"}:
            raise RuntimeError("Expected prepare, apply or refresh")
        {"prepare":prepare,"apply":apply,"refresh":refresh}[sys.argv[1]](*values())
    except RuntimeError as exc:
        print("IMPORT STOPPED:",str(exc),flush=True)
        sys.exit(1)
    except Exception as exc:
        print("IMPORT STOPPED:",type(exc).__name__,"- inspect the run; prior insert batches may have committed.",flush=True)
        sys.exit(1)
