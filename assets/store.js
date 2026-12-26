"use strict";
// Read-only storefront connection. This is the existing PUBLIC Supabase browser key.
// Never substitute a service-role key or an Impact API token here.
const SUPABASE_URL = "https://mjetwdjwucymmmrgzwcr.supabase.co";
const SUPABASE_KEY = "sb_publishable_agC9QXDTsSnQ2wooArot0Q_meElOOkY";
const BATCH = 1000, PER_PAGE = 24;
const TITLES = {all:"Discover products",kitchen:"Kitchen & Dining",sports:"Sports, Cycling & Outdoors",auto:"Automotive",home:"Home & Garden",electronics:"Electronics & Technology",fashion:"Fashion & Accessories",beauty:"Beauty & Personal Care",health:"Health & Wellness",tools:"Tools & Home Improvement",travel:"Travel",software:"Business & Software",other:"Other Products"};
const HELIUM = "https://i.helium10.com/VOK9x3";
const $ = id => document.getElementById(id);
const search = $("searchInput"), category = $("categoryFilter"), brand = $("brandFilter"), price = $("priceFilter"), sort = $("sortFilter");
let products = [], filtered = [], page = 1, status = "loading", loadGeneration = 0;
const norm = v => String(v ?? "").normalize("NFKC").toLowerCase().replace(/[®™©]/g,"").replace(/\s+/g," ").trim();
function brandKey(p) {
  const t = norm(p.brand || p.merchant).replace(/\bmigration\b/g,"").trim();
  if (/\bsidi\b/.test(t)) return "sidi";
  if (/innova/.test(t)) return "innova";
  if (/\bdowan\b/.test(t)) return "dowan";
  return t || "other";
}
function brandName(p) {
  const b = brandKey(p);
  if(b==="sidi")return "Sidi"; if(b==="innova")return "Innova";
  if(b==="chefman")return "Chefman"; if(b==="dowan")return "Dowan";
  return String(p.brand || p.merchant || "Other brands").replace(/\s+migration\b/ig,"").trim();
}
function niche(p) {
  const b = norm(p.brand)+" "+norm(p.merchant), t = norm([p.category,p.subcategory,p.title].filter(Boolean).join(" "));
  if (/innova/.test(b) || /\b(obd[12]?|automotive|car scanner|car diagnostic|vehicle diagnostic|code reader|car adapter)\b/.test(t)) return "auto";
  if (/chefman|dowan/.test(b)) return "kitchen";
  if (/sidi/.test(b)) return "sports";
  if (/martinic|helium 10|zerobounce|clearcrm/.test(b) || /\b(software|plugin|subscription|digital download|crm)\b/.test(t)) return "software";
  if (/protoarc/.test(b)) return /\b(chair|desk|furniture)\b/.test(t) ? "home" : "electronics";
  if (/\b(kitchen|cooking|cookware|dining|tableware|drinkware|appliance|kettle|coffee maker|air fryer|toaster)\b/.test(t)) return "kitchen";
  if (/\b(cycling|bicycle|bike|sports?|outdoors?|running|cycling shoes|camping)\b/.test(t)) return "sports";
  if (/\b(travel|luggage|hotel|flight|vacation|accommodation|tour)\b/.test(t)) return "travel";
  if (/\b(beauty|cosmetics?|skincare|skin care|hair care|makeup)\b/.test(t)) return "beauty";
  if (/\b(health|wellness|fitness)\b/.test(t)) return "health";
  if (/\b(tools?|hardware|home improvement|drill|wrench)\b/.test(t)) return "tools";
  if (/\b(electronics?|computer|phone|technology|audio|camera|keyboard|mouse|headphones)\b/.test(t)) return "electronics";
  if (/\b(fashion|clothing|apparel|jewelry|watch|handbag|shoes?)\b/.test(t)) return "fashion";
  if (/\b(home|garden|furniture|decor|bedding|chair)\b/.test(t)) return "home";
  return "other";
}
function safeURL(value, image=false) {
  try {const u=new URL(String(value));return (image?u.protocol==="https:":(u.protocol==="https:"||u.protocol==="http:"))?u.href:"";}catch{return "";}
}
function amount(p){if(p.price===null||p.price===undefined||p.price==="")return null;const n=Number(p.price);return Number.isFinite(n)&&n>=0?n:null;}
function currency(p){return String(p.currency||"USD").toUpperCase();}
function formatPrice(p){const n=amount(p);if(n===null)return "See retailer";try{return new Intl.NumberFormat("en-US",{style:"currency",currency:currency(p)}).format(n);}catch{return currency(p)+" "+n.toFixed(2);}}
function dedupe(rows){
  const keys=new Map();
  for(const p of rows){
    if(!p.title || !safeURL(p.affiliate_url))continue;
    const b=brandKey(p), n=amount(p), key=b==="sidi"?"sidi|"+norm(p.title):[b,norm(p.title),currency(p),n===null?"":n.toFixed(2)].join("|");
    const existing=keys.get(key);
    if(!existing||(!safeURL(existing.image_url,true)&&safeURL(p.image_url,true)))keys.set(key,p);
  }
  return Array.from(keys.values(),p=>({...p,_brand:brandKey(p),_niche:niche(p),_search:norm([p.title,p.brand,p.merchant,p.category,p.subcategory,brandName(p),TITLES[niche(p)]].join(" "))}));
}
function isAccessory(p){return /\b(adapter|cable|screw|plate|insert|replacement|spare|buckle|cover|liner|key chain|toe insert|heel cup|spacer|retention|connector|extension|spare parts)\b/.test(norm(p.title));}
function featuredOrder(list){
  // Interleave brands so the first page isn't simply an alphabetical block of replacement parts.
  const rank=p=> (safeURL(p.image_url,true)?3:0)+(amount(p)!==null&&amount(p)>=20?3:0)-(isAccessory(p)?8:0);
  const groups=new Map();
  for(const p of list){const key=p._brand;if(!groups.has(key))groups.set(key,[]);groups.get(key).push(p);}
  for(const g of groups.values())g.sort((a,b)=>rank(b)-rank(a)||String(a.title).localeCompare(String(b.title)));
  const priority=["chefman","dowan","sidi","innova","protoarc"];
  const buckets=[...groups].sort((a,b)=>{const ax=priority.indexOf(a[0]),bx=priority.indexOf(b[0]);return (ax<0?99:ax)-(bx<0?99:bx)||a[0].localeCompare(b[0]);}).map(x=>x[1]);
  const result=[];for(let i=0;;i++){let count=0;for(const g of buckets){if(g[i]){result.push(g[i]);count++;}}if(!count)break;}return result;
}
function make(tag,cls,content){const e=document.createElement(tag);if(cls)e.className=cls;if(content!==undefined)e.textContent=content;return e;}
function link(label,url,cls){const a=make("a",cls,label);a.href=url;a.target="_blank";a.rel="sponsored nofollow noopener noreferrer";return a;}
function createCard(p){
  const article=make("article","product-card"), photo=make("div","product-image"), url=safeURL(p.image_url,true);
  const missing=()=>photo.replaceChildren(make("span","image-missing","Product image unavailable"));
  if(url){const img=make("img");img.src=url;img.alt=String(p.title);img.loading="lazy";img.decoding="async";img.addEventListener("error",missing,{once:true});photo.append(img);}else missing();
  const info=make("div","product-info"), title=make("h3","product-title",String(p.title)), a=link("View at retailer",safeURL(p.affiliate_url),"shop-button");
  a.append(make("span","","↗"));a.setAttribute("aria-label","View "+p.title+" at retailer (affiliate link)");
  info.append(make("div","brand",brandName(p)),title,make("div","price",formatPrice(p)),make("div","price-note","Retailer price · may change"),a);article.append(photo,info);return article;
}
function heliumCard(){
  const card=make("article","product-card"),img=make("div","product-image software-visual"),mark=make("span","software-icon","H10"),info=make("div","product-info");img.append(mark,make("span","","Helium 10"));info.append(make("div","brand","Helium 10"),make("h3","product-title","E-commerce research and seller tools"),make("div","price","See plans"),make("div","price-note","Affiliate software offer"),link("Explore Helium 10 ↗",HELIUM,"shop-button"));card.append(img,info);return card;
}
function priceMatch(p){
  if(price.value==="all")return true;if(currency(p)!=="USD")return false;
  const n=amount(p);if(n===null)return false;
  return {under25:n<25,"25to50":n>=25&&n<50,"50to100":n>=50&&n<100,"100to250":n>=100&&n<250,"250plus":n>=250}[price.value]??true;
}
function softwareMatches(){
  const words=norm(search.value).replace(/helium10/g,"helium 10").split(" ").filter(Boolean);
  return (category.value==="software"||(category.value==="all"&&words.length>0))&&brand.value==="all"&&price.value==="all"&&words.every(x=>"helium 10 amazon tiktok shop seller ecommerce software business digital product research listing optimization analytics".includes(x));
}
function applyFilters(reset=true){
  if(reset)page=1;
  document.querySelectorAll("[data-niche]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.niche===category.value)));
  $("currentNicheTitle").textContent=TITLES[category.value]||"Discover products";
  if(status!=="ready")return;
  const words=norm(search.value).split(" ").filter(Boolean);
  filtered=products.filter(p=>(category.value==="all"||p._niche===category.value)&&(brand.value==="all"||p._brand===brand.value)&&priceMatch(p)&&words.every(w=>p._search.includes(w)));
  if(sort.value==="featured")filtered=featuredOrder(filtered);
  else if(sort.value==="name")filtered.sort((a,b)=>String(a.title).localeCompare(String(b.title)));
  else {
    const dir=sort.value==="priceAsc"?1:-1;
    // Never compare unlike currencies; unknown and non-USD prices follow the USD results.
    const value=p=>currency(p)==="USD"?amount(p):null;
    filtered.sort((a,b)=>{const x=value(a),y=value(b);if(x===null)return y===null?0:1;if(y===null)return -1;return dir*(x-y);});
  }
  render();
}
function render(){
  const grid=$("productGrid");grid.setAttribute("aria-busy","false");grid.replaceChildren();
  const showSoftware=softwareMatches(), total=filtered.length+(showSoftware?1:0), totalPages=Math.max(1,Math.ceil(total/PER_PAGE));
  page=Math.min(Math.max(1,page),totalPages);
  $("productCount").textContent=filtered.length.toLocaleString()+" product"+(filtered.length===1?"":"s")+(showSoftware?" + 1 software offer":" available");
  if(!total){
    $("rangeInfo").textContent="No matching listings";
    const e=make("div","empty-state");e.append(make("h3","","No matching listings yet"),make("p","","Try another department, a different search, or reset your filters."));
    const btn=make("button","subtle","Browse all products");btn.addEventListener("click",()=>resetFilters(false));e.append(btn);grid.append(e);$("pagination").hidden=true;return;
  }
  const start=(page-1)*PER_PAGE;
  const items=showSoftware?[null,...filtered]:filtered;
  grid.append(...items.slice(start,start+PER_PAGE).map(p=>p?createCard(p):heliumCard()));
  $("rangeInfo").textContent="Showing "+(start+1)+"–"+Math.min(start+PER_PAGE,total)+" of "+total.toLocaleString();
  $("pagination").hidden=totalPages<=1;$("pageInfo").textContent="Page "+page+" of "+totalPages;
  $("previousButton").disabled=page<=1;$("nextButton").disabled=page>=totalPages;
}
function updateBrandOptions(){
  const map=new Map();for(const p of products){if(category.value==="all"||p._niche===category.value)map.set(p._brand,brandName(p));}
  const selected=brand.value;
  brand.replaceChildren(new Option("All brands","all"),...[...map].sort((a,b)=>a[1].localeCompare(b[1])).map(([key,name])=>new Option(name,key)));
  brand.value=map.has(selected)?selected:"all";
}
function resetFilters(scroll=false){search.value="";category.value="all";price.value="all";sort.value="featured";updateBrandOptions();brand.value="all";applyFilters();if(scroll)scrollProducts();}
function scrollProducts(){ $("products").scrollIntoView({behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth"}); }
function selectNiche(n){if(!TITLES[n])return;category.value=n;search.value="";price.value="all";brand.value="all";updateBrandOptions();applyFilters();scrollProducts();}
function updateDepartments(){
  const buckets=new Map();for(const p of featuredOrder(products)){if(!buckets.has(p._niche))buckets.set(p._niche,[]);buckets.get(p._niche).push(p);}
  for(const node of document.querySelectorAll("[data-dept-count]")){
    const key=node.dataset.deptCount,n=buckets.get(key)?.length||0;
    node.textContent=key==="software"?(n?n+" products + 1 offer":"1 software offer"):(n?n.toLocaleString()+" products":"No listings yet");
  }
  for(const img of document.querySelectorAll("[data-dept-image]")){
    const items=buckets.get(img.dataset.deptImage)||[], item=items.find(p=>!isAccessory(p)&&safeURL(p.image_url,true))||items.find(p=>safeURL(p.image_url,true));
    img.addEventListener("error",()=>{img.removeAttribute("src");},{once:true});
    if(item)img.src=safeURL(item.image_url,true);
  }
  const counts=new Map();for(const p of products){const v=counts.get(p._brand)||{name:brandName(p),count:0};v.count++;counts.set(p._brand,v);}
  const tiles=$("brandTiles");tiles.replaceChildren();
  for(const [key,{name,count}] of [...counts].sort((a,b)=>b[1].count-a[1].count)){
    const button=make("button","brand-tile",name);button.append(make("small","",count.toLocaleString()+" products"));button.addEventListener("click",()=>{resetFilters();brand.value=key;applyFilters();scrollProducts();});tiles.append(button);
  }
  const h=link("Helium 10",HELIUM,"brand-tile");h.append(make("small","","Software offer ↗"));tiles.append(h);
}
async function loadProducts(){
  const token=++loadGeneration;status="loading";$("productGrid").setAttribute("aria-busy","true");$("productGrid").replaceChildren(make("div","loading-message","Loading our product catalog…"));$("productCount").textContent="Loading products…";$("pagination").hidden=true;
  try{
    const rows=[];let offset=0;
    while(true){
      const endpoint=SUPABASE_URL+"/rest/v1/products?select=title,brand,merchant,category,subcategory,image_url,price,currency,affiliate_url,availability&is_active=eq.true&order=title.asc";
      const response=await fetch(endpoint,{headers:{apikey:SUPABASE_KEY,Range:offset+"-"+(offset+BATCH-1),"Range-Unit":"items"}});
      if(!response.ok)throw Error("Catalog response "+response.status);
      const batch=await response.json();if(!Array.isArray(batch))throw Error("Unexpected catalog response");
      rows.push(...batch);if(batch.length<BATCH)break;offset+=batch.length;
      if(offset>=1000000)throw Error("Catalog safety limit");
    }
    if(token!==loadGeneration)return;
    products=dedupe(rows);status="ready";updateBrandOptions();updateDepartments();applyFilters();
  }catch(err){
    if(token!==loadGeneration)return;
    console.error("ZOE catalog:",err.message);
    status="error";$("productCount").textContent="Catalog temporarily unavailable";$("rangeInfo").textContent="Please try again";$("productGrid").setAttribute("aria-busy","false");const e=make("div","empty-state");e.append(make("h3","","We couldn’t load the catalog"),make("p","","Check your internet connection, then try again. The software offer below remains available."));const retry=make("button","primary","Retry loading products");retry.addEventListener("click",loadProducts);e.append(retry);$("productGrid").replaceChildren(e);$("brandTiles").replaceChildren(link("Helium 10 ↗",HELIUM,"brand-tile"));
  }
}
document.querySelectorAll("[data-niche]").forEach(b=>b.addEventListener("click",()=>selectNiche(b.dataset.niche)));
$("toggleDepartments").addEventListener("click",()=>{const expanded=$("toggleDepartments").getAttribute("aria-expanded")!=="true";$("toggleDepartments").setAttribute("aria-expanded",String(expanded));$("toggleDepartments").innerHTML=expanded?'Fewer departments <span aria-hidden="true">−</span>':'All departments <span aria-hidden="true">+</span>';$("moreDepartments").hidden=!expanded;});
$("searchForm").addEventListener("submit",e=>{e.preventDefault();category.value="all";brand.value="all";price.value="all";updateBrandOptions();applyFilters();scrollProducts();});
search.addEventListener("input",()=>applyFilters());
category.addEventListener("change",()=>{brand.value="all";updateBrandOptions();applyFilters();});
[brand,price,sort].forEach(e=>e.addEventListener("change",()=>applyFilters()));
$("resetFilters").addEventListener("click",()=>resetFilters());
$("previousButton").addEventListener("click",()=>{if(page>1){page--;render();scrollProducts();}});
$("nextButton").addEventListener("click",()=>{page++;render();scrollProducts();});
$("year").textContent=new Date().getFullYear();
loadProducts();
