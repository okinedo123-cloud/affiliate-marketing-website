"""Insert-only, merchant-scoped catalog batch.
Source and pre-insert plan are encrypted; only the authorized fixed snapshot
is imported. No updates or deletes of existing product records.
"""
import collections
import gzip
import hashlib
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlencode
from decimal import Decimal, InvalidOperation
from cryptography.fernet import Fernet
import impact_ftp_catalog_audit as audit
import impact_ftp_expand as expansion

DATA=Path(__file__).resolve().parents[1]/"catalogs"/"impact-two-catalogs-06-snapshot.enc"
BATCH_NAME="two-catalogs-06-2026-12-30"
# merchant, namespace, currency, tracking host, merchant destination, path
CONFIG={'Kismile': ('kismile', 'USD', 'kismile.sjv.io', 'kismile.com', '/products/'), 'KingCamp': ('kingcamp', 'USD', 'kingcampoutdoorproductscompanyhklimited.sjv.io', 'www.kingcampoutdoors.com', '/products/')}
EXPECTED={'Kismile': 213, 'KingCamp': 350}
COLS={"network","external_id","merchant","title","description","category","subcategory","brand","image_url","product_url","affiliate_url","price","currency","availability","rating","review_count","sku","upc","is_active"}
DEPARTMENTS=set(expansion.DEPARTMENTS.values())|{"Travel"}
SLUGS={v:k for k,v in expansion.DEPARTMENTS.items()}
SLUGS["Travel"]="travel"
def canonical(data):
    return json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def valid_sku(sku):
    return isinstance(sku,str) and 0<len(sku)<=160 and all(ch.isalnum() or ch in "-_.:" for ch in sku)
def external_id(merchant,sku):
    return "product_"+CONFIG[merchant][0]+"_"+hashlib.sha256(sku.encode("utf-8")).hexdigest()
def root():
    p=Path(os.environ["RUNNER_TEMP"])/"zoe-impact-two-catalogs-06"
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
        ns,cur,host,dest,path=CONFIG[p["merchant"]]
        price=Decimal(str(p["price"]))
        h,d,pa=expansion.targets(p["affiliate_url"])
        return (set(p)==COLS and p["network"]=="Impact"
                and valid_sku(p["sku"]) and p["external_id"]==external_id(p["merchant"],p["sku"])
                and p["currency"]==cur and p["availability"]=="InStock" and p["is_active"] is True
                and price.is_finite() and 0<price<=100000000
                and bool(p["title"]) and bool(p["brand"]) and bool(p["subcategory"])
                and p["category"] in DEPARTMENTS
                and h==host and d==dest and pa.startswith(path) and len(pa)>len(path)
                and p["product_url"]==p["affiliate_url"] and bool(audit.https_host(p["image_url"])))
    except (KeyError,ValueError,TypeError,InvalidOperation):return False
def payload():
    obj=json.loads(gzip.decompress(cipher().decrypt(DATA.read_bytes())))
    rows=obj.get("products")
    if obj.get("batch")!=BATCH_NAME or obj.get("version")!=1 or not isinstance(rows,list):
        raise RuntimeError("Snapshot identity or count mismatch")
    if dict(collections.Counter(p.get("merchant") for p in rows))!=EXPECTED:
        raise RuntimeError("Snapshot merchant counts do not match inspected catalog")
    if not all(validate(p) for p in rows) or len({p["external_id"] for p in rows})!=len(rows):
        raise RuntimeError("Snapshot product validation failed")
    if len({(p["merchant"], listing_key(p)) for p in rows}) != len(rows):
        raise RuntimeError("Duplicate merchant/title/price/currency in snapshot")
    return rows
def scoped(base,key,merchant,verify=False):
    rows=[];last=None
    while True:
        params={
            "select":"id,network,external_id,sku,merchant,currency,title,price,shop_retailer,is_active,shop_blocked"+(",category,subcategory,shop_department" if verify else ""),
            "merchant":{"Kismile":'in.("Kismile","KISMILE","kismile")',"KingCamp":'in.("KingCamp","Kingcamp","KINGCAMP","kingcamp")'}[merchant],"order":"id.asc","limit":"1000",
        }
        if last is not None:params["id"]="gt."+last
        page=audit.db_get(base,key,params)
        if not page:break
        for r in page:
            rid=audit.clean(r.get("id"))
            if not rid or rid==last:raise RuntimeError("Repeated or absent inventory identifier")
            last=rid;rows.append(r)
            if len(rows)>100000:raise RuntimeError("Merchant-scoped inventory safety cap")
    return rows
def inventory(base,key):
    return {name:scoped(base,key,name) for name in CONFIG}
def listing_key(row):
    title=" ".join(audit.clean(row.get("title")).casefold().split())
    price=expansion.price(row.get("price"))
    currency=audit.clean(row.get("currency")).upper()
    return (title,price,currency) if title and price and currency else None

def plan(rows,old):
    ids=collections.defaultdict(set)
    signatures=collections.defaultdict(set)
    for name,items in old.items():
        for r in items:
            sku=audit.clean(r.get("sku"));external=audit.clean(r.get("external_id"))
            if not sku:raise RuntimeError("Existing merchant record without SKU; inspect before inserting")
            ids[name].update({sku,external})
            sig=listing_key(r)
            if sig:signatures[name].add(sig)
    pending=[]
    for p in rows:
        name=p["merchant"];sig=listing_key(p)
        if p["sku"] in ids[name] or p["external_id"] in ids[name] or sig in signatures[name]:
            continue
        if not sig:raise RuntimeError("Invalid listing identity")
        pending.append(p)
        ids[name].update({p["sku"],p["external_id"]})
        signatures[name].add(sig)
    return pending
def prepare(base,key):
    rows=payload();old=inventory(base,key);pending=plan(rows,old)
    print(f"Validated snapshot: {len(rows):,} eligible listings",flush=True)
    for name in CONFIG:
        merchant_rows=[p for p in pending if p["merchant"]==name]
        print(f"{name}: existing {len(old[name]):,} | planned new {len(merchant_rows):,}")
        for cat,n in sorted(collections.Counter(p["category"] for p in merchant_rows).items()):print(f"  {cat}: {n:,}")
    print(f"Total new products planned: {len(pending):,}",flush=True)
    if os.environ.get("SNAPSHOT_MODE")=="preview":
        print("PREVIEW ONLY: no database writes.");return
    if os.environ.get("SNAPSHOT_MODE")!="import":raise RuntimeError("Invalid run mode")
    obj={"batch":BATCH_NAME,"version":1,"existing":old,"products":pending,
         "source_digest":hashlib.sha256(canonical(rows)).hexdigest()}
    raw=canonical(obj);encrypted=cipher().encrypt(gzip.compress(raw))
    if gzip.decompress(cipher().decrypt(encrypted))!=raw:raise RuntimeError("Encrypted backup verification failed")
    p=root()/"impact-two-catalogs-06-insert-plan.enc";p.write_bytes(encrypted);p.chmod(0o600)
    print("Encrypted scoped backup and insert plan verified. No writes yet.",flush=True)
def verify_keys_free(base,key,products):
    for batch in expansion.chunks(products,50):
        q="in.("+",".join('"'+p["external_id"]+'"' for p in batch)+")"
        found=audit.db_get(base,key,{"select":"external_id","network":"eq.Impact","external_id":q,"limit":"1000"})
        if found:raise RuntimeError("Planned product key already exists; rerun after reviewing inventory")
def insert_and_verify(base,key,products):
    print("Checking exact insert identities...",flush=True)
    verify_keys_free(base,key,products)
    total=0;total_visible=0
    for merchant in CONFIG:
        rows=[p for p in products if p["merchant"]==merchant]
        if not rows:continue
        print(f"=== {merchant} | insert {len(rows):,} ===",flush=True)
        submitted=0
        for batch in expansion.chunks(rows,100):
            expansion.post(base,key,"/rest/v1/products?"+urlencode({"on_conflict":"network,external_id"}),batch,"resolution=ignore-duplicates,return=minimal")
            submitted+=len(batch)
            if submitted%1000==0 or submitted==len(rows):
                print(f"  Batches submitted: {submitted:,}/{len(rows):,}",flush=True)
        current=scoped(base,key,merchant,verify=True)
        by_key={(r["network"],r["external_id"]):r for r in current}
        visible=0;departments=collections.Counter();mismatches=0
        for p in rows:
            r=by_key.get(("Impact",p["external_id"]))
            if not r or any(audit.clean(r.get(k))!=audit.clean(p[k]) for k in ("network","merchant","sku","currency","category","subcategory")):
                raise RuntimeError("Inserted record identity or category verification failed; inspect current records before retry")
            visible+=r["is_active"] is True and r["shop_blocked"] is False
            department=audit.clean(r.get("shop_department")) or "(unset)"
            departments[department]+=1
            mismatches+=department!=SLUGS.get(p["category"])
        print(f"  Verified: {len(rows):,} | visible: {visible:,}",flush=True)
        for d,n in sorted(departments.items()):print(f"  Stored department {d}: {n:,}")
        if mismatches or visible!=len(rows):print(f"  WARNING: department mismatches {mismatches:,}; hidden {len(rows)-visible:,}; inspect before changing.",flush=True)
        total+=len(rows);total_visible+=visible
    print(f"TOTAL verified newly inserted: {total:,} | visible: {total_visible:,}",flush=True)
def refresh(base,key):
    try:
        count=expansion.post(base,key,"/rest/v1/rpc/zoe_refresh_shop_facets",{})
        if not isinstance(count,int) or count<0:raise RuntimeError("Unexpected count response")
        print(f"Cached visible product count: {count:,}")
    except RuntimeError:
        print("WARNING: Cache refresh timed out or failed. Verified inserts are unaffected. Refresh counts in Supabase SQL Editor; do not reimport.",flush=True)
def apply(base,key):
    if os.environ.get("SNAPSHOT_MODE")!="import":raise RuntimeError("Import mode required")
    obj=json.loads(gzip.decompress(cipher().decrypt((root()/"impact-two-catalogs-06-insert-plan.enc").read_bytes())))
    rows=payload()
    if obj.get("batch")!=BATCH_NAME or obj.get("version")!=1 or obj.get("source_digest")!=hashlib.sha256(canonical(rows)).hexdigest():
        raise RuntimeError("Plan does not match validated source")
    current=inventory(base,key)
    if canonical(current)!=canonical(obj["existing"]) or canonical(plan(rows,current))!=canonical(obj["products"]):
        raise RuntimeError("Merchant inventory changed since preparation; rerun")
    pending=obj["products"]
    if not pending:
        print("No new products; no database writes.");return
    insert_and_verify(base,key,pending)
    print("=== TWO-CATALOG BATCH 06 IMPORT COMPLETE ===",flush=True)
if __name__=="__main__":
    try:
        if len(sys.argv)!=2 or sys.argv[1] not in {"prepare","apply","refresh"}:raise RuntimeError("Expected prepare, apply or refresh")
        {"prepare":prepare,"apply":apply,"refresh":refresh}[sys.argv[1]](*values())
    except RuntimeError as exc:
        print("IMPORT STOPPED:",str(exc),flush=True);sys.exit(1)
    except Exception as exc:
        print("IMPORT STOPPED:",type(exc).__name__,"- inspect run; earlier insert batches may have committed.",flush=True);sys.exit(1)
