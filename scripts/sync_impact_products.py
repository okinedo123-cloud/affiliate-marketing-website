"""Production sync for ZOE Amazing Shop's six primary USD Impact catalogs.
Only changes planned from complete feeds; no DELETE operations.
The existing read-only preview module supplies the tested Impact pagination
and request helpers. Backup is encrypted before any write.
"""
import base64
import collections
import gzip
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request

from cryptography.fernet import Fernet
from impact_sync_preview import (FEEDS, OPENER, brand_key, clean, compact,
                                 get, host, is_impact, load_impact,
                                 price_number, stock)

HOSTS = {"34536":"chefman.pxf.io", "32698":"dowanllc.pxf.io",
         "33598":"innovaelectronics.sjv.io", "6016":"martinic.evyy.net",
         "36142":"protoarc.sjv.io", "33784":"sidisportsrl.pxf.io"}
# Protect against major unexpected feed truncation without using fixed totals.
MIN_ROWS = {"34536":100,"32698":200,"33598":60,"6016":8,"36142":100,"33784":4000}
COLS = ("network","external_id","merchant","title","description","category",
        "subcategory","brand","image_url","product_url","affiliate_url",
        "price","currency","availability","rating","review_count","sku","upc","is_active")
BATCH = 100

def env_values():
    vals = {k:os.environ.get(k,"").strip() for k in ("IMPACT_ACCOUNT_SID","IMPACT_AUTH_TOKEN","SUPABASE_URL","SUPABASE_SECRET_KEY")}
    if not all(vals.values()):
        raise RuntimeError("Missing one or more existing Actions secrets")
    url = urlsplit(vals["SUPABASE_URL"])
    if url.scheme != "https" or not url.hostname or url.username or url.password or url.query or url.fragment:
        raise RuntimeError("Invalid Supabase URL")
    return vals

def primary(row):
    return (clean(row.get("network")),clean(row.get("external_id")))

def ids(row):
    return {clean(row.get("external_id")),clean(row.get("sku"))} - {""}

def source_ids(row):
    return {clean(row.get("CatalogItemId")),clean(row.get("Id"))} - {""}

def db_headers(key):
    headers = {"Accept":"application/json","apikey":key}
    if key.startswith("eyJ"):
        headers["Authorization"] = "Bearer " + key
    return headers

def database_snapshot(url,key,scoped=False):
    """Legacy full snapshot by default; daily sync explicitly requests its six-retailer scope."""
    headers = {**db_headers(key),"Prefer":"count=exact"}
    rows = []
    seen = set()
    expected = None
    while len(rows) < 100000:
        params = {"select":"*","order":"network.asc,external_id.asc","limit":"500","offset":str(len(rows))}
        if scoped:
            params["shop_daily_scope"]="in.(chefman,dowan,innova,martinic,protoarc,sidi)"
        result, response_headers = get(url.rstrip("/")+"/rest/v1/products?"+urlencode(params),headers,"Supabase snapshot")
        if not isinstance(result,list):
            raise RuntimeError("Unexpected database response")
        cr = next((v for k,v in response_headers.items() if k.lower()=="content-range"),"")
        try:
            total = int(cr.rsplit("/",1)[1])
        except (ValueError,IndexError):
            raise RuntimeError("Database did not supply a row count") from None
        if expected is None:
            expected = total
        if expected != total:
            raise RuntimeError("Database changed during snapshot; rerun later")
        for r in result:
            if not isinstance(r,dict):
                raise RuntimeError("Unexpected database row")
            k = primary(r)
            if not all(k) or k in seen:
                raise RuntimeError("Missing or repeated database identity")
            seen.add(k)
            rows.append(r)
        if len(rows) == expected:
            return sorted(rows,key=primary)
        if not result or len(rows) > expected:
            raise RuntimeError("Incomplete database snapshot")
    raise RuntimeError("Snapshot safety limit reached; use a scoped catalog importer")

def canonical_json(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode("utf-8")

def snapshot_hash(rows):
    return hashlib.sha256(canonical_json(rows)).hexdigest()

def cipher(key):
    # Derive a dedicated encryption key from the existing high-entropy database secret.
    # The original Supabase secret is required to decrypt this artifact.
    derived = hmac.new(key.encode(),b"zoe-impact-backup-v1",hashlib.sha256).digest()
    return Fernet(base64.urlsafe_b64encode(derived))

def save_private(path, data):
    path.write_bytes(data)
    path.chmod(0o600)

def matches(row, product):
    """Compare only fields planned for write, accounting for numeric DB types."""
    for k,v in product.items():
        old = row.get(k)
        if k == "price":
            if price_number(old) != price_number(v):
                return False
        elif k == "is_active":
            if old is not v:
                return False
        elif k in ("rating","review_count"):
            if old != v and clean(old) != clean(v):
                return False
        elif clean(old) != clean(v):
            return False
    return True

def normalized(row, feed, old=None):
    catalog,merchant,_ = feed
    old = old or {}
    cid = clean(row.get("CatalogItemId"))
    title = clean(row.get("Name"))
    api_id = "product_"+catalog+"_"+cid
    existing_api_id = clean(row.get("Id"))
    availability = stock(row.get("StockAvailability"))
    cost = price_number(row.get("CurrentPrice"))
    url = clean(row.get("Url"))
    if not cid or not title or clean(row.get("Currency")).upper()!="USD" or cost is None:
        return None,"invalid fields"
    if existing_api_id and existing_api_id != api_id:
        return None,"unexpected API item identity"
    if host(url)!=HOSTS[catalog] or not url.lower().startswith("https://"):
        return None,"unverified tracking host"
    if availability not in ("in-stock","out-of-stock"):
        return None,"unknown stock"
    image = clean(row.get("ImageUrl"))
    if not host(image) or not image.lower().startswith("https://"):
        image = clean(old.get("image_url"))
        if not host(image) or not image.lower().startswith("https://"):
            image = ""
    if not old and availability=="in-stock" and not image:
        return None,"new item missing image"
    if not old and availability=="out-of-stock":
        return None,"new out of stock"
    key = primary(old) if old else ("Impact",api_id)
    def text(field):
        return clean(row.get(field)) or None
    # Same known columns as the legacy importer. Preserve ratings/reviews and
    # an existing useful image if the new feed omits it.
    return {
        "network":key[0],"external_id":key[1],"merchant":merchant,
        "title":title,"description":text("Description"),"category":text("Category"),
        "subcategory":text("SubCategory"),"brand":text("Manufacturer") or merchant,
        "image_url":image or None,"product_url":url,"affiliate_url":url,
        "price":cost,"currency":"USD","availability":"InStock" if availability=="in-stock" else "OutOfStock",
        "rating":old.get("rating"),"review_count":old.get("review_count"),
        "sku":cid,"upc":text("Gtin") or old.get("upc"),"is_active":availability=="in-stock" and old.get("shop_blocked") is not True,
    },None

def deactivate_duplicate(old):
    # Preserve all known content and identity; only hide the redundant row.
    result = {k:old.get(k) for k in COLS}
    result["is_active"] = False
    return result

def rank_canonical(old, row):
    # Stable across days, independent of availability.
    network, external_id = primary(old)
    cid = clean(row.get("CatalogItemId"))
    api_id = clean(row.get("Id"))
    return (network!="Impact",external_id not in {cid,api_id},external_id!=cid,network,external_id)

def plan_feed(feed, rows, db, all_primary):
    catalog,merchant,key = feed
    counts = collections.Counter()
    existing = [r for r in db if brand_key(r)==key and clean(r.get("currency")).upper()=="USD"]
    by_id=collections.defaultdict(dict)
    by_title=collections.defaultdict(list)
    for r in existing:
        for ident in ids(r):
            by_id[ident][primary(r)] = r
        by_title[compact(r.get("title"))].append(r)
    candidates = {}
    reverse=collections.defaultdict(set)
    for i,r in enumerate(rows):
        matches_for_item={}
        for ident in source_ids(r):
            matches_for_item.update(by_id.get(ident,{}))
        candidates[i]=matches_for_item
        for k in matches_for_item:
            reverse[k].add(i)
    writes={}
    for i,row in enumerate(rows):
        counts["source rows"]+=1
        candidates_i=candidates[i]
        old=None
        duplicates=[]
        if candidates_i:
            if any(not is_impact(k[0]) for k in candidates_i):
                counts["held non-Impact identity"]+=1
                continue
            if any(len(reverse[k]) != 1 for k in candidates_i):
                counts["held cross-item identity"]+=1
                continue
            if len(candidates_i)>1:
                vals=list(candidates_i.values())
                names={compact(r.get("title")) for r in vals}
                # Duplicate rows must independently identify exactly one feed item,
                # use the same brand/currency and agree on the stored title.
                # Distinct titles or otherwise unclear IDs are not merged.
                if len(names)!=1 or "" in names:
                    counts["held ambiguous duplicates"]+=1
                    continue
                vals.sort(key=lambda r:rank_canonical(r,row))
                old,duplicates=vals[0],vals[1:]
                counts["duplicate groups reconciled"]+=1
            else:
                old=next(iter(candidates_i.values()))
        else:
            # Avoid introducing overlap with an independently imported item.
            # Same-title Impact variants can be legitimate; other-network matches are held.
            if any(not is_impact(r.get("network")) for r in by_title.get(compact(row.get("Name")),[])):
                counts["held other-network title overlap"]+=1
                continue
        product,reason=normalized(row,feed,old)
        if reason:
            counts[reason]+=1
            continue
        pkey=primary(product)
        if old is None and pkey in all_primary:
            counts["held new primary-key collision"]+=1
            continue
        if pkey in writes:
            raise RuntimeError(f"{merchant}: proposed database key repeated")
        if old is None:
            counts["new available products"]+=1
            writes[pkey]=product
        elif matches(old,product):
            counts["unchanged products"]+=1
        else:
            counts["existing products updated"]+=1
            if old.get("is_active") is True and not product["is_active"]:
                counts["out-of-stock products hidden"]+=1
            if old.get("is_active") is False and product["is_active"]:
                counts["back-in-stock products reactivated"]+=1
            writes[pkey]=product
        for dup in duplicates:
            dkey=primary(dup)
            if dkey in writes:
                raise RuntimeError(f"{merchant}: duplicate plan key repeated")
            if dup.get("is_active") is not False:
                writes[dkey]=deactivate_duplicate(dup)
                counts["duplicate rows hidden"]+=1
    # Missing products are held, not deleted or automatically hidden.
    for r in existing:
        if is_impact(r.get("network")) and r.get("is_active") is True and primary(r) not in reverse:
            counts["active rows absent from feed (held)"]+=1
    return writes,counts

def write_batch(url,key,rows,insert_only=False):
    headers={**db_headers(key),"Content-Type":"application/json","Prefer":("resolution=ignore-duplicates,return=minimal" if insert_only else "resolution=merge-duplicates,return=minimal")}
    endpoint=url.rstrip("/")+"/rest/v1/products?"+urlencode({"on_conflict":"network,external_id"})
    data=canonical_json(rows)
    for attempt in range(3):
        try:
            request=Request(endpoint,data=data,headers=headers,method="POST")
            with OPENER.open(request,timeout=75) as response:
                if response.status not in (200,201,204):
                    raise RuntimeError(f"Unexpected database write status {response.status}")
                return
        except HTTPError as error:
            if error.code in (429,500,502,503,504) and attempt<2:
                time.sleep(3*(attempt+1))
                continue
            raise RuntimeError(f"Database upsert HTTP {error.code}") from None
        except (URLError,TimeoutError):
            if attempt<2:
                time.sleep(3*(attempt+1))
                continue
            raise RuntimeError("Database upsert request failed; check backup and run log") from None

def count_inventory(url,key,visible=False):
    params={"select":"external_id","limit":"1"}
    if visible:
        params.update({"is_active":"eq.true","shop_blocked":"eq.false"})
    _,headers=get(url.rstrip("/")+"/rest/v1/products?"+urlencode(params),{**db_headers(key),"Prefer":"count=exact"},"Database count")
    cr=next((v for k,v in headers.items() if k.lower()=="content-range"),"")
    try:
        return int(cr.rsplit("/",1)[1])
    except (ValueError,IndexError):
        raise RuntimeError("Database count unavailable") from None

def refresh_catalog_facets(url,key):
    """Update cached public counts after the verified daily import."""
    endpoint=url.rstrip("/")+"/rest/v1/rpc/zoe_refresh_shop_facets"
    headers={**db_headers(key),"Content-Type":"application/json"}
    for attempt in range(3):
        try:
            with OPENER.open(Request(endpoint,data=b"{}",headers=headers,method="POST"),timeout=75) as response:
                n=json.load(response)
                if not isinstance(n,int) or n<0:
                    raise RuntimeError("Unexpected cached count response")
                print("Cached visible database records:",n,flush=True)
                return
        except (HTTPError,URLError,TimeoutError,ValueError):
            if attempt<2:
                time.sleep(4*(attempt+1))
                continue
            raise RuntimeError("Products were verified, but catalog count cache refresh failed; rerun safely.") from None

def verify_new_keys_free(url,key,products,existing):
    """Check proposed inserts across every merchant, not just the scoped backup."""
    grouped=collections.defaultdict(list)
    for row in products:
        net,external=primary(row)
        if (net,external) not in existing:
            grouped[net].append(external)
    for net,ids_ in grouped.items():
        for start in range(0,len(ids_),40):
            # PostgREST IN quoted strings, escaping literal quotes and backslashes.
            quoted=[json.dumps(v,ensure_ascii=False) for v in ids_[start:start+40]]
            params={"select":"network,external_id","network":"eq."+net,"external_id":"in.("+",".join(quoted)+")","limit":"40"}
            rows,_=get(url.rstrip("/")+"/rest/v1/products?"+urlencode(params),db_headers(key),"Cross-catalog key collision check")
            if not isinstance(rows,list) or rows:
                raise RuntimeError("Proposed new key already exists outside daily snapshot; no writes")

def folder():
    root=Path(os.environ["RUNNER_TEMP"])/"zoe-impact-sync"
    root.mkdir(mode=0o700,exist_ok=True)
    root.chmod(0o700)
    return root

def prepare(values, root):
    mode=os.environ.get("SYNC_MODE","preview")
    if mode not in ("preview","sync"):
        raise RuntimeError("Invalid sync mode")
    db=database_snapshot(values["SUPABASE_URL"],values["SUPABASE_SECRET_KEY"],scoped=True)
    print("Scoped daily database snapshot:",len(db),"rows.",flush=True)
    try:
        print("Total database rows:",count_inventory(values["SUPABASE_URL"],values["SUPABASE_SECRET_KEY"]),flush=True)
    except RuntimeError:
        print("Overall exact database count unavailable; scoped snapshot succeeded.")
    all_primary={primary(r):r for r in db}
    writes={}
    total=collections.Counter()
    for feed in FEEDS:
        catalog,merchant,_=feed
        print(f"\n=== {merchant} | {catalog} ===",flush=True)
        rows=load_impact(values["IMPACT_ACCOUNT_SID"],values["IMPACT_AUTH_TOKEN"],catalog)
        if len(rows)<MIN_ROWS[catalog]:
            raise RuntimeError(f"{merchant}: unusually small feed; database unchanged")
        proposed,counts=plan_feed(feed,rows,db,all_primary)
        if set(writes)&set(proposed):
            raise RuntimeError("Cross-brand key collision")
        writes.update(proposed)
        total.update(counts)
        for k,v in sorted(counts.items()):
            print(f"  {k}: {v:,}",flush=True)
    print("\n=== SYNC PLAN TOTALS ===")
    for k,v in sorted(total.items()):
        print(f"{k}: {v:,}")
    print("Rows planned for insert/update:",len(writes),flush=True)
    if total["source rows"]<5000 or len(writes)>22000:
        raise RuntimeError("Unexpected total; stopped before writing")
    verify_new_keys_free(values["SUPABASE_URL"],values["SUPABASE_SECRET_KEY"],list(writes.values()),all_primary)
    if mode=="preview":
        print("PREVIEW ONLY: no changes were made.")
        return
    plan={"version":2,"scope":"six-daily-merchants","snapshot_hash":snapshot_hash(db),"products":list(writes.values())}
    # Encrypt scoped pre-import rows and list of affected keys. Artifact contains
    # no readable product data and no credentials. Keep original secret for restore.
    backup={"format":"zoe-impact-backup-v1","scope":"six-daily-merchants","products":db,
            "affected_keys":[list(k) for k in writes],"snapshot_sha256":plan["snapshot_hash"]}
    compressed=gzip.compress(canonical_json(backup),compresslevel=6)
    encryption=cipher(values["SUPABASE_SECRET_KEY"])
    encrypted=encryption.encrypt(compressed)
    if encryption.decrypt(encrypted)!=compressed:
        raise RuntimeError("Backup verification failed")
    save_private(root/"products-before.enc", encrypted)
    save_private(root/"plan.json",canonical_json(plan))
    print("Verified encrypted pre-import backup prepared; no writes have occurred.",flush=True)

def apply(values,root):
    if os.environ.get("SYNC_MODE")!="sync":
        raise RuntimeError("Write mode not authorized by workflow")
    plan=json.loads((root/"plan.json").read_bytes())
    backup=json.loads(gzip.decompress(cipher(values["SUPABASE_SECRET_KEY"]).decrypt((root/"products-before.enc").read_bytes())))
    if plan.get("scope")!="six-daily-merchants" or backup.get("scope")!="six-daily-merchants":
        raise RuntimeError("Wrong backup scope")
    if backup["snapshot_sha256"]!=plan["snapshot_hash"] or snapshot_hash(backup["products"])!=plan["snapshot_hash"]:
        raise RuntimeError("Backup/plan verification failed")
    products=plan["products"]
    if len(products)!=len({primary(p) for p in products}) or {primary(p) for p in products}!={tuple(k) for k in backup["affected_keys"]}:
        raise RuntimeError("Plan keys do not match backup")
    current=database_snapshot(values["SUPABASE_URL"],values["SUPABASE_SECRET_KEY"],scoped=True)
    if snapshot_hash(current)!=plan["snapshot_hash"]:
        raise RuntimeError("Database changed since backup; rerun safely")
    existing={primary(r) for r in current}
    verify_new_keys_free(values["SUPABASE_URL"],values["SUPABASE_SECRET_KEY"],products,existing)
    print("Scoped backup and current database verified. Applying approved plan.",flush=True)
    for start in range(0,len(products),BATCH):
        batch=products[start:start+BATCH]
        updates=[p for p in batch if primary(p) in existing]
        inserts=[p for p in batch if primary(p) not in existing]
        if updates: write_batch(values["SUPABASE_URL"],values["SUPABASE_SECRET_KEY"],updates)
        if inserts: write_batch(values["SUPABASE_URL"],values["SUPABASE_SECRET_KEY"],inserts,insert_only=True)
        count=min(start+BATCH,len(products))
        if count%1000==0 or count==len(products):
            print(f"  Applied {count:,}/{len(products):,} records.",flush=True)
    verified=database_snapshot(values["SUPABASE_URL"],values["SUPABASE_SECRET_KEY"],scoped=True)
    by_primary={primary(r):r for r in verified}
    failed=sum(not pkey in by_primary or not matches(by_primary[pkey],p) for p in products for pkey in [primary(p)])
    if failed:
        raise RuntimeError(f"Post-import verification found {failed} mismatches; encrypted backup retained")
    print("=== IMPACT SYNC COMPLETE ===")
    print("Inserted/updated/hidden rows verified:",len(products))
    print("Scoped daily records:",len(verified))
    refresh_catalog_facets(values["SUPABASE_URL"],values["SUPABASE_SECRET_KEY"])
    try:
        print("Database records:",count_inventory(values["SUPABASE_URL"],values["SUPABASE_SECRET_KEY"]))
    except RuntimeError:
        print("Overall exact database count unavailable; scoped verification passed.")
    for _,merchant,key in FEEDS:
        print(merchant, "| active:",sum(r.get("is_active") is True and r.get("shop_blocked") is not True and brand_key(r)==key for r in verified))
    print("No database rows deleted. Unresolved or absent items were held.")

def main():
    if len(sys.argv)!=2 or sys.argv[1] not in ("prepare","apply"):
        raise RuntimeError("Usage: sync_impact_products.py prepare|apply")
    values=env_values()
    root=folder()
    if sys.argv[1]=="prepare":
        prepare(values,root)
    else:
        apply(values,root)

if __name__=="__main__":
    try:
        main()
    except RuntimeError as exc:
        print("SYNC STOPPED:",str(exc),file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print("SYNC STOPPED:",type(exc).__name__,"- review the run; errors may follow a partial batch write.",file=sys.stderr)
        sys.exit(1)
