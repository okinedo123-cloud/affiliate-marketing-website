"""Manual, insert-only pilot for previously validated FTP merchant destinations.

Preview builds a deterministic product plan without changing the database.
Insert requires the exact SHA256 shown by a fresh preview; it re-downloads,
revalidates and reconciles the feeds. Existing rows are never updated/deleted.
Other merchant feeds are audited for destination review, not published yet.
"""
import collections
import csv
import gzip
import hashlib
import html
import io
import json
import os
import re
import sys
import tempfile
from decimal import Decimal, InvalidOperation
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request
from urllib.error import HTTPError, URLError

import impact_ftp_catalog_audit as audit

# Verified from prior user-supplied feeds/importers, not inferred from a generic
# Impact suffix. Destination restrictions are retailer- and region-specific.
APPROVED = {
    "38460": ("Simply Wholesale (AU)", "AUD", "simplywholesaleau.onepath.io",
              {"www.simplywholesale.com.au"}, ("/products/",), "simply_wholesale_au"),
    "4639": ("Lenovo India", "INR", "lenovo-in.zlvv.net",
             {"www.lenovo.com"}, ("/in/en/", "/in/outletin/"), "4639"),
    "37601": ("Lasko", "USD", "lasko.sjv.io",
              {"lasko.com","www.lasko.com"}, ("/products/",), "37601"),
    "37202": ("Dreame Norway", "NOK", "dreamenorway.sjv.io",
              {"no.dreametech.com"}, ("/products/",), "37202"),
}
# The remaining feeds are inspected for normalized categories / destinations.
# Their destination allowlists will be configured only after review.
REVIEW = {
    "36078": ("WeiliandaHome", "USD"),
    "35729": ("EN Store", "USD"),
    "26699": ("Macrosoft", "EUR"),
    "39026": ("Sports Research", "USD"),
    "33668": ("Philips Home Access", "USD"),
    "38482": ("Pioneer-AV.com", "USD"),
    "38135": ("Shenzhen Wintech", "USD"),
    "32587": ("Vitality Cycles", "USD"),
    "37630": ("BrandsMart USA", "USD"),
}
DEPARTMENTS = {
 "sports":"Sports, Cycling & Outdoors","beauty":"Beauty & Personal Care",
 "hobbies":"Arts, Music & Hobbies","kitchen":"Kitchen & Dining",
 "food":"Food & Beverages","baby":"Baby, Kids & Toys",
 "tools":"Tools & Home Improvement","fashion":"Fashion & Accessories",
 "pet":"Pet Supplies","home":"Home & Garden","health":"Health & Wellness",
 "office":"Office & School Supplies","auto":"Automotive",
 "electronics":"Electronics & Technology","software":"Business & Software",
}
# Classification uses merchant taxonomy first; do not guess an unclassified
# department from a random word in a long product description.
ROOTS = {
 "apparel & accessories":"fashion","apparel and accessories":"fashion",
 "clothing":"fashion","fashion":"fashion","jewelry":"fashion",
 "animals & pet supplies":"pet","pet supplies":"pet","pets":"pet",
 "arts & entertainment":"hobbies","arts, music & hobbies":"hobbies",
 "arts & crafts":"hobbies","media":"hobbies","musical instruments":"hobbies",
 "baby & toddler":"baby","baby, kids & toys":"baby","toys & games":"baby",
 "toys":"baby","baby & kids":"baby","electronics":"electronics",
 "electronics & technology":"electronics","computers":"electronics",
 "cameras & optics":"electronics","hardware":"tools","tools":"tools",
 "tools & home improvement":"tools","home improvement":"tools",
 "home & garden":"home","home and garden":"home","furniture":"home",
 "homewares":"home","home":"home","kitchen & dining":"kitchen",
 "kitchen":"kitchen","office supplies":"office","office & school supplies":"office",
 "sporting goods":"sports","sports & outdoors":"sports","sports, cycling & outdoors":"sports",
 "sports":"sports","outdoors":"sports","vehicles & parts":"auto",
 "automotive":"auto","vehicle parts & accessories":"auto",
 "food, beverages & tobacco":"food","food & beverages":"food",
 "health & beauty":"health","health & wellness":"health","beauty & personal care":"beauty",
 "software":"software","business & software":"software",
}
# Explicitly hold goods requiring special eligibility or policy review. This
# is deliberately conservative; feed text remains untrusted and no seller
# description is rendered or executed by the importer.
SPECIAL = re.compile(
 r"\b(?:firearms?|ammunition|gunpowder|explosives?|airguns?|airsoft guns?|"
 r"pepper spray|stun guns?|tasers?|switchblades?|kabar|"
 r"vapes?|vaping|e-cigarettes?|nicotine|tobacco|cigarettes?|"
 r"cannabis|marijuana|cbd|thc|kratom|"
 r"prescription required|prescription only|rx only|professional use only|"
 r"anabolic steroids?|weight loss pills?|diet pills?|"
 r"sex toys?|adult toys?|pornography|"
 r"beer|wine|whisky|whiskey|vodka|tequila|"
 r"surveillance spyware|hidden spy camera)\b", re.I)
SKU_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,159}$")
HOST_RE = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
MAX_TOTAL = 15000
BATCH = 100

def clean(v):
    return audit.clean(v)

def plain(v, limit):
    x=html.unescape(clean(v))
    x=re.sub(r"<[^>]*>", " ",x)
    x=re.sub(r"[\x00-\x1f\x7f]+"," ",x)
    return " ".join(x.split())[:limit]

def department(row,cid):
    paths=[plain(row.get(k),500) for k in ("Category","Product Type")]
    for path in paths:
        parts=[s.strip().lower() for s in re.split(r"\s*(?:>|\|)\s*",path) if s.strip()]
        if not parts:
            continue
        key=ROOTS.get(parts[0])
        if key:
            joined=" > ".join(parts)
            if key=="home" and re.search(r"\b(kitchen|cookware|dining|tableware|bakeware|food preparation)\b",joined):
                key="kitchen"
            elif key=="health" and re.search(r"\b(personal care|beauty|cosmetics|hair care|skin care|skincare|makeup|fragrance)\b",joined):
                key="beauty"
            sub=plain(re.split(r"\s*(?:>|\|)\s*",path)[-1],150)
            return DEPARTMENTS[key],sub or DEPARTMENTS[key]
    return None

def targets(url):
    host=audit.https_host(url)
    try:
        p=urlsplit(url)
        u=parse_qs(p.query, max_num_fields=100).get("u",[])
        if len(u)!=1: return host,"",""
        t=urlsplit(u[0])
        target=audit.https_host(u[0])
        if not HOST_RE.fullmatch(host) or not HOST_RE.fullmatch(target):
            return "","",""
        return host,target,t.path
    except (ValueError,TypeError):
        return "","",""

def price(v):
    try:
        p=Decimal(clean(v))
        if not p.is_finite() or p<=0 or p>100000000: return None
        return format(p.normalize(),"f")
    except (InvalidOperation,ValueError):
        return None

def normalize(row,cid,merchant,currency,existing,approved,stats,hosts):
    sku=clean(row.get("Unique Merchant SKU"))
    cur=clean(row.get("Currency")).upper()
    if not SKU_RE.fullmatch(sku) or cur!=currency:
        stats["invalid SKU or wrong regional currency"]+=1; return None
    old=set()
    for identity in {sku,"product_"+cid+"_"+sku,
                     "product_"+(approved[-1] if approved else cid)+"_"+sku}:
        old.update(existing.get(identity,()))
    if old:
        stats["existing SKU (all currencies held)"]+=1; return None
    if audit.compact(row.get("Stock Availability")) not in {"y","yes","true","1","instock","available"}:
        stats["not explicitly available"]+=1; return None
    title=plain(row.get("Product Name"),250)
    value=price(row.get("Current Price"))
    image=clean(row.get("Image URL"))
    link=clean(row.get("Product URL"))
    if not title or value is None or not audit.https_host(image) or len(image)>2500 or len(link)>6000:
        stats["invalid title, price or image"]+=1; return None
    h,dest,p=targets(link)
    if not h or not dest or not any(h.endswith("."+s) for s in audit.TRACKING_SUFFIXES):
        stats["affiliate URL or destination requires review"]+=1; return None
    hosts[(h,dest)]+=1
    if SPECIAL.search(" ".join([title,clean(row.get("Category")),clean(row.get("Product Type"))])):
        stats["special eligibility review"]+=1; return None
    condition=audit.compact(row.get("Condition"))
    if cid=="4639":
        if p.startswith("/in/outletin/"):
            title=title[:220]+" (India · Refurbished)"
        elif p.startswith("/in/en/") and condition in {"","new"}:
            title=title[:220]+" (India · New)"
        else:
            stats["Lenovo market/condition review"]+=1; return None
    elif condition not in {"","new"}:
        stats["non-new condition review"]+=1; return None
    cat=department(row,cid)
    if not cat:
        stats["unmapped department held"]+=1; return None
    stats["classified candidates (before destination approval)"]+=1
    if not approved:
        stats["merchant destination not yet approved"]+=1;return None
    if h!=approved[2] or dest not in approved[3] or not any(p.startswith(prefix) for prefix in approved[4]):
        stats["merchant destination/path not on approved list"]+=1;return None
    category,sub=cat
    desc=plain(row.get("Product Description"),3000)
    return {
        "network":"Impact","external_id":"product_"+approved[-1]+"_"+sku,
        "merchant":merchant,"title":title,"description":desc or None,
        "category":category,"subcategory":sub,
        "brand":plain(row.get("Manufacturer"),150) or merchant,
        "image_url":image,"product_url":link,"affiliate_url":link,
        "price":value,"currency":currency,"availability":"InStock",
        "rating":None,"review_count":None,"sku":sku,
        "upc":plain(row.get("UPC") or row.get("EAN"),40) or None,"is_active":True,
    }

def feed_plan(file,cid,expected,existing,missing):
    approved=APPROVED.get(cid)
    merchant,currency=(approved[:2] if approved else REVIEW[cid])
    stats=collections.Counter()
    hosts=collections.Counter()
    seen=collections.Counter()
    proposed={}
    unknown_roots=collections.Counter()
    with gzip.open(file,"rb") as f:
        with io.TextIOWrapper(io.BufferedReader(audit.BoundedRaw(f)),encoding="utf-8-sig",newline="") as t:
            reader=csv.DictReader(t,delimiter="\t",strict=True)
            required={"Unique Merchant SKU","Product Name","Product URL","Image URL","Current Price","Stock Availability","Currency","Category","Product Type","Condition"}
            if not required.issubset(reader.fieldnames or []) or len(set(reader.fieldnames or []))!=len(reader.fieldnames or []):
                raise RuntimeError("Unexpected standardized columns")
            for row in reader:
                stats["source rows"]+=1
                if stats["source rows"]>audit.MAX_FEED_ROWS: raise RuntimeError("Feed size cap")
                if None in row or any(row[k] is None for k in required):
                    stats["malformed rows"]+=1;continue
                sku=clean(row.get("Unique Merchant SKU"))
                seen[sku]+=1
                before=stats["unmapped department held"]
                item=normalize(row,cid,merchant,currency,existing,approved,stats,hosts)
                if stats["unmapped department held"]>before:
                    root=plain(re.split(r"\s*(?:>|\|)\s*",clean(row.get("Category") or row.get("Product Type")))[0],80)
                    if re.fullmatch(r"[A-Za-z0-9 &,()/+_-]{1,80}",root):
                        unknown_roots[root]+=1
                    else:
                        unknown_roots["(empty or nonstandard category)"]+=1
                if item: proposed[sku]=item
    result=[p for sku,p in proposed.items() if seen[sku]==1]
    stats["duplicate proposed SKUs held"]=len(proposed)-len(result)
    if stats["source rows"]!=expected or stats["malformed rows"] or missing:
        stats["feed withheld due to manifest/identity inconsistency"]=len(result)
        result=[]
    stats["approved inserts planned"]=len(result)
    for k,n in sorted(stats.items()):print(f"  {k}: {n:,}")
    for (h,d),n in hosts.most_common(10):print(f"  Tracking host: {h} | destination: {d} | candidates: {n:,}")
    for root,n in unknown_roots.most_common(12):print(f"  Held category root {root}: {n:,}")
    for cat,n in collections.Counter(p["category"] for p in result).most_common():
        print(f"  Department {cat}: {n:,}")
    return result

def values():
    for k in ("IMPACT_FTP_USERNAME","IMPACT_FTP_PASSWORD","SUPABASE_URL","SUPABASE_SECRET_KEY"):
        if not os.environ.get(k): raise RuntimeError("Missing required repository secret: "+k)
    # audit.inventory independently validates exact Supabase project hostname.
    return os.environ["SUPABASE_URL"].strip().rstrip("/"),os.environ["SUPABASE_SECRET_KEY"]

def plan():
    identities,counts,missing=audit.inventory()
    result=[]
    with tempfile.TemporaryDirectory(prefix="zoe-ftp-expand-") as root:
        mf=os.path.join(root,"manifest.xml")
        audit.download("/catalogs_info_file.xml",mf,2*1024*1024)
        with open(mf,"rb") as stream:manifest=audit.load_manifest(stream.read())
        for cid in list(APPROVED)+list(REVIEW):
            name=(APPROVED.get(cid) or REVIEW[cid])[0]
            print(f"\n=== {name} | existing records: {counts[cid]:,} ===",flush=True)
            spec=manifest.get(cid)
            if cid=="36078" and not spec: spec=manifest.get("36079")
            if not spec:
                print("  Catalog absent; held.",flush=True);continue
            path,count=spec
            local=os.path.join(root,"feed.gz")
            try:
                audit.download(path,local,audit.MAX_COMPRESSED)
                result.extend(feed_plan(local,cid,count,identities[cid],missing[cid]))
            except (OSError,EOFError,ValueError,csv.Error,RuntimeError):
                # Approved feed errors must fail the plan rather than permit an
                # unreviewed partial write. Nonapproved feed errors are held.
                print("  Feed failed validation; held.",flush=True)
                if cid in APPROVED: raise RuntimeError("Approved feed not fully validated") from None
            finally:
                if os.path.exists(local):os.unlink(local)
            print("",flush=True)
    if len(result)>MAX_TOTAL:raise RuntimeError("Insert plan safety cap exceeded")
    result.sort(key=lambda p:(p["network"],p["external_id"]))
    if len({(p["network"],p["external_id"]) for p in result})!=len(result):
        raise RuntimeError("Duplicate database key in planned insert")
    return result

def digest(products):
    return hashlib.sha256(json.dumps(products,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def chunks(rows,n):
    for i in range(0,len(rows),n):yield rows[i:i+n]

def check_rows(base,key,rows):
    # SKU character whitelist makes a quoted PostgREST in-list safe.
    out={}
    for batch in chunks(rows,25):
        flt="in.("+",".join('"'+p["external_id"]+'"' for p in batch)+")"
        found=audit.db_get(base,key,{"select":"network,external_id,merchant,sku,currency,category,shop_department,shop_retailer,is_active,shop_blocked","network":"eq.Impact","external_id":flt,"limit":"1000"})
        for row in found:out[row["external_id"]]=row
    return out

def post(base,key,path,payload,prefer=None):
    headers={"apikey":key,"Content-Type":"application/json","Accept":"application/json"}
    if key.startswith("eyJ"):headers["Authorization"]="Bearer "+key
    if prefer:headers["Prefer"]=prefer
    req=Request(base+path,data=json.dumps(payload,ensure_ascii=False).encode(),headers=headers,method="POST")
    try:
        with audit.OPENER.open(req,timeout=90) as response:
            data=response.read()
            return json.loads(data) if data else None
    except HTTPError as e:
        raise RuntimeError(f"Database write HTTP {e.code}; check before retrying") from None
    except (URLError,TimeoutError,ValueError):
        raise RuntimeError("Database write response uncertain; rerun preview before retrying") from None

def apply(base,key,rows):
    if check_rows(base,key,rows):
        raise RuntimeError("A planned database key already exists; rerun preview")
    done=0
    for batch in chunks(rows,BATCH):
        post(base,key,"/rest/v1/products?"+urlencode({"on_conflict":"network,external_id"}),batch,
             "resolution=ignore-duplicates,return=minimal")
        done+=len(batch)
        if done%1000==0 or done==len(rows):print(f"Insert batches submitted: {done:,}/{len(rows):,}",flush=True)
    found=check_rows(base,key,rows)
    visible=0
    department=collections.Counter()
    for p in rows:
        r=found.get(p["external_id"])
        if not r or any(clean(r.get(k))!=clean(p.get(k)) for k in ("network","merchant","sku","currency","category")):
            raise RuntimeError("Inserted identity or category verification failed; inspect before retry")
        if r.get("is_active") is True and r.get("shop_blocked") is False:
            visible+=1
        department[clean(r.get("shop_department")) or "(unset)"]+=1
    print(f"Verified product records: {len(found):,} | visible: {visible:,}",flush=True)
    for label,n in sorted(department.items()):print(f"  Stored department {label}: {n:,}")
    # Refresh only after verifying identity and category; no existing product
    # flags, prices, stock or descriptions are updated by this workflow.
    cached=post(base,key,"/rest/v1/rpc/zoe_refresh_shop_facets",{})
    if not isinstance(cached,int) or cached<0:
        raise RuntimeError("New records verified, but cached count refresh did not return a count")
    print(f"Cached visible product count: {cached:,}",flush=True)

def main():
    base,key=values()
    mode=os.environ.get("FTP_EXPANSION_MODE","preview")
    if mode not in {"preview","insert"}:raise RuntimeError("Invalid workflow mode")
    if mode=="insert" and not re.fullmatch(r"[0-9a-fA-F]{64}",os.environ.get("FTP_APPROVED_PLAN","").strip()):
        raise RuntimeError("Insert requires the complete preview plan SHA256")
    print("=== IMPACT FTP EXPANSION: "+mode.upper()+" ===",flush=True)
    products=plan()
    hashvalue=digest(products)
    print(f"\nApproved insert candidates: {len(products):,}")
    print("Plan SHA256:",hashvalue,flush=True)
    if mode=="preview":
        print("PREVIEW ONLY. No database writes.")
        return
    if not products:
        print("No eligible new products; no database writes.")
        return
    if os.environ.get("FTP_APPROVED_PLAN","").strip().lower()!=hashvalue:
        raise RuntimeError("Approval hash does not match current plan; run preview and approve the new hash")
    apply(base,key,products)
    print("=== FTP INSERT VERIFIED === No existing product records updated or deleted.",flush=True)

if __name__=="__main__":
    try:main()
    except (RuntimeError,OSError,ValueError,KeyError,EOFError,csv.Error) as e:
        # Only RuntimeError messages written in this script or audit are safe to
        # print. Other exception text may contain feed data or credentials.
        print("EXPANSION STOPPED:",str(e) if isinstance(e,RuntimeError) else type(e).__name__,flush=True)
        print("If insert mode was selected, earlier batches may have committed. Resume with preview; do not blindly retry.",flush=True)
        sys.exit(1)
