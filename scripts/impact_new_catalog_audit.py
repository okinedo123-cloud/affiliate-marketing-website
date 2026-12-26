"""Read-only audit of newly authorized catalogs; do not modify products."""
import collections
import os
import re
import sys

from impact_sync_preview import load_impact, load_database, clean, compact, host, stock, price_number, is_impact

# Brand-specific tracking hosts are the actual hosts from supplied affiliate links.
# USD labels are not enough to establish regional eligibility.
FEEDS = [
    ("38135","Shenzhen Wintech / Dymesty","wintech",("wintech","dymesty"),"shenzhenwintechinnovationtechnologycoltd.sjv.io","USD","primary"),
    ("39026","Sports Research","sportsresearch",("sportsresearch",),"sportsresearch.onepath.io","USD","primary"),
    ("38482","Pioneer-AV.com","pioneerav",("pioneerav","pioneer"),"esiinternationalenterprises.sjv.io","USD","primary"),
    ("32587","Vitality Cycles","vitalitycycles",("vitalitycycles",),"vitalitycycles.sjv.io","USD","primary"),
    ("33668","Philips Home Access","philipshomeaccess",("philipshomeaccess",),"idlespacetechnologycompanycoltd.pxf.io","USD","primary"),
    ("37601","Lasko","lasko",("lasko",),"lasko.sjv.io","USD","primary"),
    ("37630","BrandsMart USA","brandsmart",("brandsmart",),"brandsmartusa.sjv.io","USD","primary"),
    ("4639","Lenovo India","lenovoindia",("lenovoindia",),"lenovo-in.zlvv.net","USD","region-only"),
    ("37202","Dreame Norway","dreame",("dreamenorway","dreamenorge","dreame"),"dreamenorway.sjv.io","NOK","region-only"),
]
# Only fixed aliases are used; do not associate all unrelated manufacturers
# with a retailer that happens to carry their products.
def existing_brand(row, aliases):
    merchant = compact(row.get("merchant"))
    manufacturer = compact(row.get("brand"))
    keys = [compact(a) for a in aliases]
    return any(a and a in merchant for a in keys) or (not merchant and any(a and a in manufacturer for a in keys))

def safe_label(value):
    s = " ".join(clean(value).split())
    return s[:90] if s and re.fullmatch(r"[\w .,&()'®™/+>–-]+",s,re.UNICODE) else "(blank/other)"

def audit_feed(feed,rows,db):
    catalog,name,key,aliases,expected_host,expected_currency,mode=feed
    c=collections.Counter()
    currencies=collections.Counter()
    links=collections.Counter()
    categories=collections.Counter()
    manufacturers=collections.Counter()
    invalid_reasons=collections.Counter()
    existing=[r for r in db if existing_brand(r,aliases)]
    existing_ids=collections.defaultdict(dict)
    for r in existing:
        primary=(clean(r.get("network")),clean(r.get("external_id")))
        for rid in {clean(r.get("external_id")),clean(r.get("sku"))}-{""}:
            existing_ids[rid][primary]=r
    print("Existing brand rows:",len(existing),"| active:",sum(r.get("is_active") is True for r in existing))
    print("Expected currency:",expected_currency,"| Region mode:",mode)
    source_keys=set()
    for row in rows:
        cid=clean(row.get("CatalogItemId"))
        api_id=clean(row.get("Id"))
        url=clean(row.get("Url"))
        image=clean(row.get("ImageUrl"))
        currency=clean(row.get("Currency")).upper()
        avail=stock(row.get("StockAvailability"))
        c["source"]+=1
        c[avail]+=1
        currencies[currency or "(missing)"]+=1
        h=host(url)
        if h:
            links[h]+=1
        categories[safe_label(row.get("Category"))]+=1
        manufacturers[safe_label(row.get("Manufacturer"))]+=1
        if cid:
            source_keys.add(cid)
        bad=[]
        if not cid: bad.append("missing catalog item ID")
        if not clean(row.get("Name")):bad.append("missing title")
        if not api_id or api_id!="product_"+catalog+"_"+cid:bad.append("unexpected API identity")
        if currency!=expected_currency:bad.append("currency mismatch")
        if price_number(row.get("CurrentPrice")) is None:bad.append("invalid/missing price")
        if h!=expected_host or not url.lower().startswith("https://"):bad.append("unverified tracking link")
        if not host(image) or not image.lower().startswith("https://"):
            c["image missing/non-HTTPS"]+=1
            bad.append("image missing/non-HTTPS")
        if bad:
            c["held invalid or unverified"]+=1
            invalid_reasons.update(bad)
        found={}
        for rid in {cid,api_id}-{""}:
            found.update(existing_ids.get(rid,{}))
        if len(found)>1:
            c["ambiguous existing identity"]+=1
        elif found:
            c["existing identity matched"]+=1
            if not is_impact(next(iter(found))[0]):
                c["other-network identity"]+=1
        elif not bad and avail=="in-stock":
            if mode=="primary":
                c["new available candidate"]+=1
            else:
                c["available regional candidate (held)"]+=1
    print("Currencies:",", ".join(f"{safe_label(k)}={v:,}" for k,v in currencies.items()))
    print("Tracking-link hosts (no full URLs):")
    for h,n in links.most_common(10):
        # Catalog URLs may be public, but do not leak URLs with embedded secrets.
        label=h if re.fullmatch(r"[a-z0-9.-]{1,120}",h) else "(other host)"
        print(" ",label,":",n)
    print("Top catalog categories:")
    for label,n in categories.most_common(8):
        print(" ",label,":",n)
    print("Top manufacturers:")
    for label,n in manufacturers.most_common(6):
        print(" ",label,":",n)
    for label,n in sorted(c.items()):
        print(f"  {label}: {n:,}")
    if invalid_reasons:
        print("Reasons for held records (may overlap):")
        for label,n in sorted(invalid_reasons.items()):
            print(f"  {label}: {n:,}")
    return c

def main():
    env={k:os.environ.get(k,"").strip() for k in ("IMPACT_ACCOUNT_SID","IMPACT_AUTH_TOKEN","SUPABASE_URL","SUPABASE_SECRET_KEY")}
    if not all(env.values()):
        raise RuntimeError("Existing Actions secrets missing")
    db=load_database(env["SUPABASE_URL"],env["SUPABASE_SECRET_KEY"])
    totals=collections.Counter()
    regional=collections.Counter()
    print("=== NEW IMPACT CATALOG AUDIT ===",flush=True)
    errors=0
    for feed in FEEDS:
        catalog,name,*_=feed
        print(f"\n{name} | catalog {catalog}",flush=True)
        try:
            rows=load_impact(env["IMPACT_ACCOUNT_SID"],env["IMPACT_AUTH_TOKEN"],catalog)
            c=audit_feed(feed,rows,db)
            (regional if feed[-1]=="region-only" else totals).update(c)
        except RuntimeError as e:
            print("  Feed held:",str(e),flush=True)
            errors+=1
    print("\n=== PRIMARY USD EXPANSION TOTALS ===")
    for k,v in sorted(totals.items()): print(f"{k}: {v:,}")
    print("\n=== REGIONAL FEEDS (NOT FOR AUTOMATIC USD IMPORT YET) ===")
    for k,v in sorted(regional.items()): print(f"{k}: {v:,}")
    print("Feed errors:",errors)
    print("READ ONLY: no changes to database or existing daily workflow.")
    if errors: sys.exit(1)

if __name__=="__main__":
    try: main()
    except RuntimeError as e:
        print("AUDIT STOPPED:",str(e),file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print("AUDIT STOPPED:",type(e).__name__,file=sys.stderr)
        sys.exit(1)
