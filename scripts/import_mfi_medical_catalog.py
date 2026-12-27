"""Insert-only, resumable MFI Medical catalog import.
All source records retained. Existing product data/visibility is never overwritten.
Uses existing catalog encryption secret and scoped insertion manifest.
"""
import collections
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from urllib.parse import urlencode, urlsplit, parse_qs
from urllib.request import Request
from urllib.error import HTTPError, URLError

from cryptography.fernet import Fernet
import sync_impact_products as live
from impact_sync_preview import clean, host, price_number, get

DATA=Path(__file__).resolve().parents[1]/"catalogs"/"mfi-medical"
CATALOG="mfi_medical"
PREFIX="product_mfi_medical_"
MERCHANT="MFI Medical"
EXPECTED=156301
SOURCE_SHA="bb7e68ea58e7b824b410f28ce7ec03e87f9a9c58c88cfb80efedbea49d59b6c4"
BATCH=250
CHECK_FIELDS="network,external_id,merchant,sku,is_active,availability,shop_blocked"
def sha(value):return hashlib.sha256(value).hexdigest()
def fail(msg):raise RuntimeError(msg)
def env():
    vals={k:os.environ.get(k,"").strip() for k in ("SUPABASE_URL","SUPABASE_SECRET_KEY","BRANDSMART_IMPORT_KEY")}
    if not all(vals.values()):fail("Missing existing repository secrets")
    u=urlsplit(vals["SUPABASE_URL"])
    if u.scheme!="https" or not u.hostname or u.username or u.password or u.query or u.fragment:fail("Invalid Supabase URL")
    return vals
def folder():
    root=Path(os.environ["RUNNER_TEMP"])/"zoe-mfi-medical"
    root.mkdir(mode=0o700,exist_ok=True);root.chmod(0o700)
    return root
def db_get(v,params,label):
    return get(v["SUPABASE_URL"].rstrip("/")+"/rest/v1/products?"+urlencode(params),live.db_headers(v["SUPABASE_SECRET_KEY"]),label)[0]
def payload_manifest():
    raw=(DATA/"manifest.json").read_bytes()
    m=json.loads(raw)
    if m.get("snapshot_id")!=CATALOG or m.get("merchant")!=MERCHANT or m.get("records")!=EXPECTED or m.get("source_sha256")!=SOURCE_SHA or m.get("market")!="US" or m.get("currency")!="USD":fail("Unexpected catalog manifest")
    shards=m.get("shards",[])
    if len(shards)!=16 or sum(x["rows"] for x in shards)!=EXPECTED:fail("Unexpected shard list")
    for i,x in enumerate(shards,1):
        if x["file"]!=f"part-{i:03d}.enc" or not 1<=x["rows"]<=10000 or sha((DATA/x["file"]).read_bytes())!=x["sha256"]:fail("Catalog shard integrity failed")
    return m,sha(raw)
def validate(p):
    if set(p)!=set(live.COLS):fail("Unexpected product columns")
    sku=clean(p.get("sku"));pk=live.primary(p)
    if not sku or pk!=("Impact",PREFIX+sku) or p.get("merchant")!=MERCHANT or p.get("currency")!="USD" or p.get("category") not in {"Health & Wellness","Office & School Supplies"} or not clean(p.get("subcategory")) or not clean(p.get("title")) or not clean(p.get("brand")):fail("Invalid product identity or required fields")
    price=price_number(p.get("price"))
    if price is None or price<=0:fail("Invalid catalog price")
    u=clean(p.get("affiliate_url"))
    if u!=p.get("product_url") or not u.startswith("https://") or host(u)!="mfimedical.sjv.io":fail("Unexpected tracking URL")
    target=urlsplit(parse_qs(urlsplit(u).query).get("u",[""])[0])
    if target.scheme!="https" or host(target.geturl()) not in ("mfimedical.com","www.mfimedical.com") or not target.path.startswith("/products/"):fail("Unexpected merchant destination")
    img=p.get("image_url")
    if img and (not clean(img).startswith("https://") or not host(img)):fail("Invalid image URL")
    if type(p.get("is_active")) is not bool or p.get("availability") not in ("InStock","OutOfStock"):fail("Invalid availability")
    if p["is_active"] and (not img or p["availability"]!="InStock" or not clean(p["description"]).startswith("Catalog condition: Factory New.")):fail("Invalid visible record")
    return pk
def iter_products(v,m):
    cipher=Fernet(v["BRANDSMART_IMPORT_KEY"].encode())
    seen=set()
    for sh in m["shards"]:
        enc=(DATA/sh["file"]).read_bytes()
        if sha(enc)!=sh["sha256"]:fail("Encrypted shard changed")
        d=json.loads(gzip.decompress(cipher.decrypt(enc)))
        rows=d.get("products")
        if d.get("snapshot_id")!=CATALOG or not isinstance(rows,list) or len(rows)!=sh["rows"]:fail("Invalid shard contents")
        for p in rows:
            key=validate(p)
            if key in seen:fail("Repeated catalog identity")
            seen.add(key)
            yield p
    if len(seen)!=EXPECTED:fail("Incomplete catalog")
def scope_rows(v):
    """Keyset scan of only MFI rows; other merchants are never loaded."""
    # Reject any preexisting non-Impact identity in the MFI retailer scope.
    bad=db_get(v,{"select":"network,external_id","shop_retailer":"eq.mfi-medical","network":"neq.Impact","limit":"1"},"MFI incompatible identity preflight")
    if not isinstance(bad,list) or bad:fail("Existing non-Impact MFI records require review")
    base={"select":CHECK_FIELDS,"shop_retailer":"eq.mfi-medical","network":"eq.Impact","order":"external_id.asc","limit":"500"}
    rows=[];seen=set();last=None
    while True:
        q=dict(base)
        if last is not None:q["external_id"]="gt."+last
        batch=db_get(v,q,"MFI scoped identity scan")
        if not isinstance(batch,list):fail("Unexpected scoped response")
        for r in batch:
            key=live.primary(r)
            if key[0]!="Impact" or not key[1].startswith(PREFIX) or r.get("merchant")!=MERCHANT or key[1]!=PREFIX+clean(r.get("sku")) or key in seen:fail("Existing MFI identity requires review")
            seen.add(key);rows.append(r)
        if len(batch)<500:break
        last_new=clean(batch[-1].get("external_id"))
        if not last_new or last==last_new or len(rows)>EXPECTED+10000:fail("Scope paging safety limit")
        last=last_new
    return sorted(rows,key=live.primary)

def read_missing(v,keys):
    """Lookup only the exact keys not returned by an insert response."""
    result={}
    for i in range(0,len(keys),100):
        chunk=keys[i:i+100]
        quoted=",".join(json.dumps(k[1],ensure_ascii=False) for k in chunk)
        rows=db_get(v,{"select":CHECK_FIELDS,"network":"eq.Impact","external_id":"in.("+quoted+")","limit":str(len(chunk))},"MFI collision verification")
        if not isinstance(rows,list):fail("Unexpected reconciliation result")
        for r in rows:result[live.primary(r)]=r
    return result

def insert_batch(v,rows):
    endpoint=v["SUPABASE_URL"].rstrip("/")+"/rest/v1/products?"+urlencode({"on_conflict":"network,external_id","select":CHECK_FIELDS})
    headers={**live.db_headers(v["SUPABASE_SECRET_KEY"]),"Content-Type":"application/json","Prefer":"resolution=ignore-duplicates,return=representation"}
    wanted={live.primary(p):p for p in rows}
    returned=None
    for attempt in range(3):
        try:
            with live.OPENER.open(Request(endpoint,data=live.canonical_json(rows),headers=headers,method="POST"),timeout=75) as response:
                returned=json.load(response)
                if not isinstance(returned,list):fail("Unexpected insert response")
                break
        except HTTPError as exc:
            if exc.code in (429,500,502,503,504) and attempt<2:time.sleep(4*(attempt+1));continue
            fail(f"Insert HTTP {exc.code}; previous verified batches are retained; rerun safely")
        except (URLError,TimeoutError,ValueError):
            if attempt<2:time.sleep(4*(attempt+1));continue
            fail("Insert response unavailable; previous batches retained; rerun safely")
    if returned is None:fail("Missing insert response")
    verified={}
    for r in returned:
        k=live.primary(r)
        if k not in wanted or k in verified:fail("Unexpected inserted identity")
        p=wanted[k]
        if not all(r.get(field)==p[field] for field in ("merchant","sku","is_active","availability")) or r.get("shop_blocked") is not False:fail("Inserted record verification failed")
        verified[k]=r
    missing=sorted(set(wanted)-set(verified))
    if missing:
        # Retry may have committed an earlier request. No merge/update is ever used.
        found=read_missing(v,missing)
        for k in missing:
            r=found.get(k,{})
            if r.get("merchant")!=MERCHANT or r.get("sku")!=wanted[k]["sku"]:fail("Unexpected cross-catalog key collision; no existing records changed")
    return len(wanted),len(returned)

def prepare(v,root):
    m,manifest_sha=payload_manifest()
    existing=scope_rows(v);known={live.primary(p) for p in existing}
    stats=collections.Counter()
    keys=set()
    for p in iter_products(v,m):
        key=live.primary(p);keys.add(key)
        stats["source rows"]+=1
        stats["visible in source" if p["is_active"] else "held in source"]+=1
        stats["in stock" if p["availability"]=="InStock" else "out of stock"]+=1
        stats["existing" if key in known else "new"]+=1
        if key not in known and p["is_active"]:stats["new visible"]+=1
    if stats["source rows"]!=EXPECTED or stats["in stock"]!=150135 or stats["out of stock"]!=6166:fail("Source count verification failed")
    print("=== MFI MEDICAL CATALOG PLAN ===",flush=True)
    for k,n in sorted(stats.items()):print(f"{k}: {n:,}",flush=True)
    for reason,n in sorted(m["reasons"].items()):print(f"  {reason}: {n:,}")
    print(f"Existing MFI rows absent from supplied catalog (retained): {len(known-keys):,}")
    try:
        total=live.count_inventory(v["SUPABASE_URL"],v["SUPABASE_SECRET_KEY"])
        print(f"Database rows before: {total:,}; projected total: {total+stats['new']:,}")
    except RuntimeError:print("Overall count unavailable, but scoped verification succeeded.")
    mode=os.environ.get("SYNC_MODE","preview")
    if mode=="preview":print("PREVIEW ONLY. No writes.");return
    if mode!="sync":fail("Invalid mode")
    # Insert-only plan: retain exact preexisting identities and immutable planned source.
    # Not a full database backup; existing rows will not be written or deleted.
    backup={"version":1,"manifest_sha256":manifest_sha,"existing":existing,"existing_sha256":live.snapshot_hash(existing),"new_count":stats["new"],"new_visible":stats["new visible"]}
    raw=gzip.compress(live.canonical_json(backup),compresslevel=6)
    encrypted=live.cipher(v["SUPABASE_SECRET_KEY"]).encrypt(raw)
    if live.cipher(v["SUPABASE_SECRET_KEY"]).decrypt(encrypted)!=raw:fail("Insertion manifest verification failed")
    live.save_private(root/"insertion-plan.enc",encrypted)
    print("Encrypted scoped insertion plan verified; no database writes yet.")
def apply(v,root):
    if os.environ.get("SYNC_MODE")!="sync":fail("Sync mode not authorized")
    m,manifest_sha=payload_manifest()
    backup=json.loads(gzip.decompress(live.cipher(v["SUPABASE_SECRET_KEY"]).decrypt((root/"insertion-plan.enc").read_bytes())))
    if backup["manifest_sha256"]!=manifest_sha or live.snapshot_hash(backup["existing"])!=backup["existing_sha256"]:fail("Insertion plan integrity failed")
    now=scope_rows(v)
    if live.snapshot_hash(now)!=backup["existing_sha256"]:fail("MFI scope changed since preview; rerun")
    known={live.primary(r) for r in now};batch=[];n=0;newly_returned=0
    print("Approved source and existing MFI rows verified. Inserting in bounded batches.",flush=True)
    for p in iter_products(v,m):
        if live.primary(p) in known:continue
        batch.append(p)
        if len(batch)==BATCH:
            a,b=insert_batch(v,batch);n+=a;newly_returned+=b;batch=[]
            if n%5000==0:print(f"  Verified {n:,}/{backup['new_count']:,} planned records.",flush=True)
    if batch:
        a,b=insert_batch(v,batch);n+=a;newly_returned+=b
    if n!=backup["new_count"]:fail("Final planned insert count mismatch")
    print("=== MFI MEDICAL IMPORT VERIFIED ===",flush=True)
    print(f"Planned records verified present: {n:,}")
    print(f"New insert response rows verified: {newly_returned:,}")
    print(f"Previously existing rows preserved: {len(known):,}")
    print(f"Source catalog records verified present: {EXPECTED:,}")
    print("No existing records updated, activated, or deleted.")
    try:
        live.refresh_catalog_facets(v["SUPABASE_URL"],v["SUPABASE_SECRET_KEY"])
    except RuntimeError:
        print("IMPORTANT: Product import verified; cached totals need manual refresh in SQL Editor: select public.zoe_refresh_shop_facets();")
    try:
        print("Database records:",live.count_inventory(v["SUPABASE_URL"],v["SUPABASE_SECRET_KEY"]))
    except RuntimeError:print("Overall exact count unavailable; catalog insertion verification passed.")
def main():
    if len(sys.argv)!=2 or sys.argv[1] not in ("prepare","apply"):fail("Usage: prepare|apply")
    v=env();root=folder()
    if sys.argv[1]=="prepare":prepare(v,root)
    else:apply(v,root)
if __name__=="__main__":
    try:main()
    except Exception as exc:
        # Never dump payload data, URLs, or secrets.
        print("IMPORT STOPPED:",str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__,file=sys.stderr)
        sys.exit(1)
