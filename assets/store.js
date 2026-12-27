"use strict";
// Read-only storefront connection. This is the existing PUBLIC Supabase browser key.
// Never substitute a service-role key or an Impact API token here.
const SUPABASE_URL = "https://mjetwdjwucymmmrgzwcr.supabase.co";
const SUPABASE_KEY = "sb_publishable_agC9QXDTsSnQ2wooArot0Q_meElOOkY";
const BATCH = 1000, PER_PAGE = 24;
const TITLES = {all:"Discover products",kitchen:"Kitchen & Dining",sports:"Sports, Cycling & Outdoors",auto:"Automotive",home:"Home & Garden",electronics:"Electronics & Technology",fashion:"Fashion & Accessories",beauty:"Beauty & Personal Care",health:"Health & Wellness",tools:"Tools & Home Improvement",travel:"Travel",software:"Business & Software",pet:"Pet Supplies",office:"Office & School Supplies",baby:"Baby, Kids & Toys",hobbies:"Arts, Music & Hobbies",food:"Food & Beverages",other:"Other Products"};
const HELIUM = "https://i.helium10.com/VOK9x3";
// Direct booking and rewards offers, separate from the product database.
// Use only approved tracking links supplied by the store owner.
const TRAVEL_OFFERS = [
  {id:"travel:pelago",brand:"Pelago by Singapore Airlines",label:"Tours & experiences",title:"Explore tours, attractions and activities",description:"Discover things to do, sightseeing tours, attractions and travel experiences.",keywords:"travel vacation tours attractions tickets activities experiences sightseeing Singapore",url:"https://pelago.pxf.io/jRA6v0",logo:"https://cdn4.impact.com/display-campaign-image/137872.gif",button:"Explore experiences",type:"booking",style:"pelago"},
  {id:"travel:trip1",brand:"trip1",label:"Hotels & stays",title:"Find accommodation for your next trip",description:"Explore hotel and accommodation offers. Search your destination and dates on the partner site.",keywords:"travel hotel hotels accommodation stays vacation lodging rooms",url:"https://trivialou.pxf.io/KB116x",logo:"https://cdn2.impact.com/display-logo-via-campaign/53191.gif",button:"Find accommodation",type:"booking",style:"trip1"},
  {id:"travel:copa",brand:"Copa Airlines ConnectMiles",label:"Airline rewards",title:"Explore ConnectMiles reward miles",description:"Purchase eligible ConnectMiles reward miles for your future travel plans. This is a miles offer, not a flight booking.",keywords:"travel copa connectmiles airline loyalty rewards miles points award flight",url:"https://copa.sjv.io/mOxbKq",button:"Explore reward miles",type:"rewards",style:"copa"},
  {"id":"travel:hilton","brand":"Hilton Honors","label":"Hotel rewards","title":"Explore Hilton Honors points","description":"Purchase eligible Hilton Honors points for future reward stays. Check the program terms and redemption availability.","keywords":"travel hilton honors hotel loyalty rewards points accommodation","url":"https://hilton.ijrn.net/DyD16o","button":"Explore reward points","type":"rewards","style":"hotelrewards"},
  {"id":"travel:hyatt","brand":"World of Hyatt","label":"Hotel rewards","title":"Explore World of Hyatt points","description":"Purchase eligible World of Hyatt points for future reward stays. Hotel bookings are not included in this offer.","keywords":"travel hyatt world of hyatt hotel loyalty rewards points accommodation","url":"https://hyatt.jewn.net/3JbAzr","button":"Explore reward points","type":"rewards","style":"hotelrewards"},
  {"id":"travel:jetblue","brand":"JetBlue TrueBlue","label":"Airline rewards","title":"Explore TrueBlue reward points","description":"Purchase eligible TrueBlue points through the partner offer. Check the program terms before buying.","keywords":"travel jetblue trueblue airline loyalty rewards points","url":"https://jetblue.jyeh.net/MKJJLK","button":"Explore reward points","type":"rewards","style":"airline"},
  {"id":"travel:flyingblue","brand":"Air France–KLM Flying Blue","label":"Airline rewards","title":"Explore Flying Blue reward miles","description":"Discover Flying Blue miles offers and current eligibility. Reward miles are not flight tickets.","keywords":"travel air france klm flying blue airline loyalty rewards miles points","url":"https://afklm.tcux.net/N9APxv","button":"Explore reward miles","type":"rewards","style":"airline"},
  {"id":"travel:alaska","brand":"Alaska Airlines Atmos Rewards","label":"Airline rewards","title":"Explore Atmos Rewards points","description":"Discover eligible Alaska Airlines Atmos Rewards points offers for future travel. Check the partner’s terms.","keywords":"travel alaska airlines atmos rewards airline loyalty points miles","url":"https://alaska.gqco.net/YRWoAm","button":"Explore reward points","type":"rewards","style":"airline"},
  {"id":"travel:southwest","brand":"Southwest Airlines Rapid Rewards","label":"Airline rewards","title":"Explore Rapid Rewards points","description":"Purchase eligible Rapid Rewards points and review the applicable program terms before buying.","keywords":"travel southwest airlines rapid rewards airline loyalty points","url":"https://swa.eyjo.net/3J616X","button":"Explore reward points","type":"rewards","style":"airline"},
  {"id":"travel:united","brand":"United Airlines MileagePlus","label":"Airline rewards","title":"Explore MileagePlus reward miles","description":"Purchase eligible MileagePlus miles for future award travel. This is a miles offer, not a flight booking.","keywords":"travel united airlines mileageplus airline loyalty rewards miles points","url":"https://united.elfm.net/9VRRYy","button":"Explore reward miles","type":"rewards","style":"airline"}
];
// Partner offers supplement catalog listings. They are not product records.
const PARTNER_OFFERS = [
  {"id":"simply-wholesale-au","brand":"Simply Wholesale (AU)","departments":["home", "auto", "pet", "tools", "health", "sports", "baby", "beauty", "fashion", "hobbies", "electronics", "kitchen", "food", "office"],"label":"Australia · Online department store","title":"Explore Simply Wholesale Australia","description":"Browse home essentials, electronics, kitchenware, furniture, fashion and sporting goods. Check Australian pricing, shipping destinations and availability with the retailer.","keywords":"simply wholesale au australia australian electronics computer consumer technology home garden furniture home improvement tools kitchen dining sporting goods outdoor sports fashion clothing jewelry household supplies","url":"https://simplywholesaleau.onepath.io/DWPYaa","logo":"https://app.impact.com/display-logo-via-campaign/58662","button":"Shop Simply Wholesale","style":"homeware"},
  {"id":"tami-tami","brand":"Tami Tami","departments":["home"],"label":"Furniture & home comfort","title":"Explore Tami Tami adjustable furniture","description":"Browse adjustable bed frames, power lift recliners and other home comfort furniture. Check product details and pricing on the retailer’s website.","keywords":"tami tami tamitami furniture home garden bed bath bedroom adjustable bed frame power lift recliner chair living room home comfort","url":"https://tamitami.sjv.io/1G0XVz","logo":"https://app.impact.com/display-logo-via-campaign/60359","button":"Shop Tami Tami","style":"homeware"},
  ...TRAVEL_OFFERS.map(o=>({...o,departments:["travel"]})),
  {"id":"innova","brand":"Innova Electronics","departments":["auto"],"label":"Automotive diagnostics","title":"Explore Innova diagnostic tools","description":"Browse automotive code readers, OBD2 scanners, multimeters and diagnostic accessories.","keywords":"automotive car vehicle obd obd2 scanner repair diagnostics multimeter","url":"https://innovaelectronics.sjv.io/QYooQ3","logo":"https://cdn3.impact.com/display-campaign-image/161650.gif","button":"Shop Innova","style":"automotive"},
  {"id":"protoarc","brand":"ProtoArc","departments":["electronics","home"],"label":"Ergonomic workspace","title":"Discover ergonomic workspace products","description":"Explore ergonomic keyboards, mice, office chairs and workspace accessories.","keywords":"electronics home office chair keyboard mouse ergonomic workspace peripherals","url":"https://protoarc.sjv.io/oNZ4QO","logo":"https://cdn2.impact.com/display-campaign-image/171962.gif","button":"Shop ProtoArc","style":"technology"},
  {"id":"chefman","brand":"Chefman","departments":["kitchen"],"label":"Kitchen appliances","title":"Explore Chefman kitchen essentials","description":"Browse countertop appliances, air fryers, kettles, coffee makers and other kitchen products.","keywords":"kitchen dining cooking appliance air fryer kettle coffee microwave toaster","url":"https://chefman.pxf.io/en99Wz","button":"Shop Chefman","style":"kitchen"},
  {"id":"dowan","brand":"DOWAN","departments":["kitchen","home"],"label":"Dining & homeware","title":"Discover DOWAN home and tableware","description":"Explore bowls, plates, dinnerware and other products for the home.","keywords":"kitchen dining home garden tableware ceramic bowls plates decor","url":"https://dowanllc.pxf.io/1G00Nm","button":"Shop DOWAN","style":"homeware"},
  {"id":"sidi","brand":"Sidi","departments":["sports"],"label":"Cycling & outdoor gear","title":"Explore Sidi footwear and gear","description":"Browse cycling shoes, performance footwear and related gear and accessories.","keywords":"sports cycling outdoors bicycle footwear shoes gear accessories","url":"https://sidisportsrl.pxf.io/gRjjE9","button":"Shop Sidi","style":"sports"},
  {"id":"helium10","brand":"Helium 10","departments":["software"],"label":"E-commerce software","title":"Explore e-commerce research and seller tools","description":"Discover product research, listing optimization and business analytics for Amazon and TikTok Shop sellers.","keywords":"software business helium10 amazon tiktok shop seller ecommerce product research analytics","url":"https://i.helium10.com/VOK9x3","logo":"https://cdn2.impact.com/display-campaign-image/147811.gif","button":"Explore Helium 10","style":"technology"},
  {"id":"zerobounce","brand":"ZeroBounce","departments":["software"],"label":"Email & marketing software","title":"Explore email validation tools","description":"Discover email verification and related tools for businesses managing email lists and communications.","keywords":"software business email verification validation marketing list email deliverability zerobounce","url":"https://aff.zerobounce.net/zzKGzW","button":"Explore ZeroBounce","style":"technology"},
  {"id":"martinic","brand":"Martinic Audio","departments":["software"],"label":"Music production software","title":"Explore music and audio plugins","description":"Discover virtual instruments and audio software for music production.","keywords":"software music audio digital plugins virtual instruments synthesizer production","url":"https://martinic.evyy.net/552JW9","button":"Explore Martinic Audio","style":"technology"},
  {"id":"philips-home-access","brand":"Philips Home Access","departments":["home","tools","electronics"],"label":"Home access & improvement","title":"Explore Philips Home Access products","description":"Discover home access, household and consumer electronics products through the partner website.","keywords":"home garden improvement tools home access household electronics","url":"https://idlespacetechnologycompanycoltd.pxf.io/R0BBQb","logo":"https://app.impact.com/display-logo-via-campaign/52805","button":"Shop Philips Home Access","style":"technology"},
  {"id":"pioneer-av","brand":"Pioneer-AV.com","departments":["electronics"],"label":"Audio & entertainment","title":"Explore Pioneer AV electronics","description":"Browse Pioneer consumer audio and video products and related electronics.","keywords":"electronics audio video audio visual entertainment consumer electronics","url":"https://esiinternationalenterprises.sjv.io/MKJJOo","logo":"https://app.impact.com/display-logo-via-campaign/59089","button":"Shop Pioneer AV","style":"technology"},
  {"id":"brandsmart","brand":"BrandsMart USA","departments":["electronics","kitchen","home"],"label":"Home & electronics","title":"Shop appliances, electronics and home essentials","description":"Explore home appliances, kitchen products, computers, consumer electronics and home furnishings.","keywords":"home garden kitchen dining appliance electronics computers gaming furniture household","url":"https://brandsmartusa.sjv.io/9VRRk3","logo":"https://app.impact.com/display-logo-via-campaign/52119","button":"Shop BrandsMart USA","style":"homeware"},
  {"id":"wintech","brand":"Shenzhen Wintech Innovation Technology","departments":["electronics"],"label":"Electronics & technology","title":"Explore Shenzhen Wintech products","description":"Browse the partner’s electronics, technology accessories and current offers on its website.","keywords":"shenzhen wintech innovation technology company computers electronics gadgets accessories gaming mobile software","url":"https://shenzhenwintechinnovationtechnologycoltd.sjv.io/VOEEEk","logo":"https://app.impact.com/display-logo-via-campaign/59508","button":"Shop Wintech","style":"technology"},
  {"id":"lenovo-india","brand":"Lenovo India","departments":["electronics"],"label":"India · Small business","title":"Explore Lenovo India small-business technology","description":"Visit Lenovo India for business computers, technology and eligible small-business registration offers. Intended for customers in India.","keywords":"lenovo india business computers laptops desktop technology accessories small business smb registration","url":"https://lenovo-in.zlvv.net/VOEEqk","button":"Explore Lenovo India","style":"technology"},
  {"id":"lasko","brand":"Lasko","departments":["home","tools","electronics"],"label":"Home comfort & electronics","title":"Explore Lasko home comfort products","description":"Browse Lasko's home comfort, consumer electronics and home improvement products on the partner website.","keywords":"lasko home garden home improvement consumer electronics fans heaters air circulation home comfort","url":"https://lasko.sjv.io/B5rrZ4","logo":"https://app.impact.com/display-logo-via-campaign/58854","button":"Shop Lasko","style":"homeware"},
  {"id":"dreame-norway","brand":"Dreame Norway","departments":["home","tools","electronics"],"label":"Norway · Home technology","title":"Discover Dreame home technology in Norway","description":"Explore robot vacuums, floor care and home technology through Dreame’s Norway storefront. Check regional availability and pricing with the retailer.","keywords":"dreame norway norge home technology electronics cleaning robot vacuum floor care household essentials home improvement","url":"https://dreamenorway.sjv.io/Ag99zJ","logo":"https://app.impact.com/display-logo-via-campaign/58399","button":"Shop Dreame Norway","style":"homeware"},
  {"id":"vitality-cycles","brand":"Vitality Cycles","departments":["health"],"label":"Health & wellness","title":"Explore Vitality Cycles","description":"Visit the partner for its health and wellness offerings. Review product details, eligibility and terms directly with the provider.","keywords":"vitality cycles wellness health nutrition personal wellness","url":"https://vitalitycycles.sjv.io/2REEOM","logo":"https://app.impact.com/display-logo-via-campaign/50305","button":"Visit Vitality Cycles","style":"homeware"},
  {"id":"ways2well","brand":"Ways2Well","departments":["health","beauty"],"label":"Health & personal care","title":"Explore Ways2Well","description":"Discover the partner’s health, wellness and personal care offerings. Review eligibility and pricing directly with the provider; consult a qualified clinician about medical services.","keywords":"ways2well wellness health beauty personal care skin care grooming nutrition","url":"https://ways2well.pxf.io/dyQQx3","logo":"https://app.impact.com/display-logo-via-campaign/54103","button":"Visit Ways2Well","style":"homeware"},
  {"id":"sports-research","brand":"Sports Research","departments":["health"],"label":"Health & wellness","title":"Explore Sports Research products","description":"Visit Sports Research for its wellness product selection. Review ingredients, directions and suitability directly with the retailer.","keywords":"sports research wellness health nutrition fitness","url":"https://sportsresearch.onepath.io/7X224V","logo":"https://app.impact.com/display-logo-via-campaign/59353","button":"Visit Sports Research","style":"sports"},
  {"id":"lotus-flow","brand":"Lotus Flow","departments":["software"],"label":"Apps & digital products","title":"Discover the Lotus Flow app","description":"Explore the Lotus Flow app and its features on the partner website. Check current pricing and subscription terms before signing up.","keywords":"lotus flow app apps download digital software mobile","url":"https://lotusflow.sjv.io/xJWWB3","logo":"https://app.impact.com/display-logo-via-campaign/60450","button":"Explore Lotus Flow","style":"technology"}
];
const $ = id => document.getElementById(id);
const search = $("searchInput"), category = $("categoryFilter"), brand = $("brandFilter"), price = $("priceFilter"), sort = $("sortFilter"), subcategory = $("subcategoryFilter");
let products = [], filtered = [], page = 1, status = "loading", loadGeneration = 0;
const norm = v => String(v ?? "").normalize("NFKC").toLowerCase().replace(/[®™©]/g,"").replace(/\s+/g," ").trim();
function brandKey(p) {
  if (/g[- ]?plus/.test(norm(p.merchant))) return "gplus-auto";
  if (/weilianda/.test(norm(p.merchant))) return "weilianda-home";
  if (/simply\s*wholesale/.test(norm(p.merchant))) return "simply-wholesale-au";
  const t = norm(p.brand || p.merchant).replace(/\bmigration\b/g,"").trim();
  if (/\bsidi\b/.test(t)) return "sidi";
  if (/innova/.test(t)) return "innova";
  if (/\bdowan\b/.test(t)) return "dowan";
  if (/protoarc/.test(t))return "protoarc";
  if (/helium\s*10/.test(t))return "helium10";
  if (/zerobounce/.test(t))return "zerobounce";
  if (/martinic/.test(t))return "martinic";
  if (/philips home access/.test(t))return "philips-home-access";
  if (/pioneer[- ]?av/.test(t))return "pioneer-av";
  if (/brands\s*mart/.test(t))return "brandsmart";
  if (/wintech/.test(t))return "wintech";
  if (/lenovo india/.test(t))return "lenovo-india";
  if (/lasko/.test(t))return "lasko";
  if (/dreame norway|dreame norge/.test(t))return "dreame-norway";
  if (/vitality cycles/.test(t))return "vitality-cycles";
  if (/ways2well/.test(t))return "ways2well";
  if (/sports research/.test(t))return "sports-research";
  if (/lotus flow/.test(t))return "lotus-flow";
  if (/tami[- ]?tami/.test(t))return "tami-tami";
  if (/simply\s*wholesale/.test(t))return "simply-wholesale-au";
  const travelKeys=[["pelago","pelago"],["trip1","trip1"],["connectmiles","copa"],["hilton honors","hilton"],["world of hyatt","hyatt"],["trueblue","jetblue"],["flying blue","flyingblue"],["atmos rewards","alaska"],["rapid rewards","southwest"],["mileageplus","united"]];
  for(const [term,id] of travelKeys){if(t.includes(term))return "travel:"+id;}
  return t || "other";
}
function brandName(p) {
  const b = brandKey(p);
  if(b==="gplus-auto")return "G-PLUS Auto";
  if(b==="weilianda-home")return "Weilianda Home";
  if(b==="sidi")return "Sidi"; if(b==="innova")return "Innova";
  if(b==="chefman")return "Chefman"; if(b==="dowan")return "Dowan";
  const partner=PARTNER_OFFERS.find(o=>o.id===b);
  if(partner)return partner.brand;
  return String(p.brand || p.merchant || "Other brands").replace(/\s+migration\b/ig,"").trim();
}
function niche(p) {
  if (/simply\s*wholesale|weilianda|g[- ]?plus/.test(norm(p.merchant))) {
    const exact=Object.keys(TITLES).find(k=>k!=="all"&&norm(TITLES[k])===norm(p.category));
    if(exact)return exact;
  }
  const b = norm(p.brand)+" "+norm(p.merchant), t = norm([p.category,p.subcategory,p.title].filter(Boolean).join(" "));
  if(brandKey(p).startsWith("travel:"))return "travel";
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
    const b=brandKey(p), n=amount(p), key=(b==="simply-wholesale-au"||b==="weilianda-home"||b==="gplus-auto")?[b,String(p.affiliate_url)].join("|"):b==="sidi"?"sidi|"+norm(p.title):[b,norm(p.title),currency(p),n===null?"":n.toFixed(2)].join("|");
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
  const result=[];let active=buckets;for(let i=0;active.length;i++){const next=[];for(const g of active){result.push(g[i]);if(i+1<g.length)next.push(g);}active=next;}return result;
}
function make(tag,cls,content){const e=document.createElement(tag);if(cls)e.className=cls;if(content!==undefined)e.textContent=content;return e;}
function link(label,url,cls){const a=make("a",cls,label);a.href=url;a.target="_blank";a.rel="sponsored nofollow noopener noreferrer";return a;}
function createCard(p){
  const article=make("article","product-card"), photo=make("div","product-image"), url=safeURL(p.image_url,true);
  const missing=()=>photo.replaceChildren(make("span","image-missing","Product image unavailable"));
  if(url){const img=make("img");img.src=url;img.alt=String(p.title);img.loading="lazy";img.decoding="async";img.addEventListener("error",missing,{once:true});photo.append(img);}else missing();
  const info=make("div","product-info"), title=make("h3","product-title",String(p.title)), a=link("View at retailer",safeURL(p.affiliate_url),"shop-button");
  a.append(make("span","","↗"));a.setAttribute("aria-label","View "+p.title+" at retailer (affiliate link)");
  info.append(make("div","brand",p._brand==="simply-wholesale-au"&&norm(p.brand)!==norm(p.merchant)?String(p.brand||"Simply Wholesale")+" · Simply Wholesale (AU)":brandName(p)),title,make("div","price",formatPrice(p)),make("div","price-note","Retailer price · may change"),a);article.append(photo,info);return article;
}
function partnerCard(offer){
  const card=make("article","product-card travel-card"),
    image=make("div","product-image travel-brand "+offer.style),
    name=make("span","travel-brand-name",offer.brand),
    info=make("div","product-info");
  image.append(name);
  if(offer.logo){
    const img=make("img");img.src=offer.logo;img.alt=offer.brand;img.loading="lazy";
    img.addEventListener("load",()=>{name.hidden=true;},{once:true});
    img.addEventListener("error",()=>{img.remove();name.hidden=false;},{once:true});
    image.append(img);
  }
  info.append(make("div","brand",offer.label),make("h3","product-title",offer.title),
    make("p","travel-description",offer.description),
    make("div","price","See partner for pricing"),make("div","price-note","Affiliate offer · terms and availability may change"),
    link(offer.button+" ↗",offer.url,"shop-button"));
  card.append(image,info);return card;
}
function matchingPartnerOffers(){
  const words=norm(search.value).replace(/helium10/g,"helium 10").split(" ").filter(Boolean);
  if((category.value==="all"&&words.length===0&&brand.value==="all")||price.value!=="all"||subcategory.value!=="all")return [];
  const matches=PARTNER_OFFERS.filter(o=>(category.value==="all"||o.departments.includes(category.value))&&(brand.value==="all"||brand.value===o.id)&&words.every(w=>norm([o.brand,o.title,o.label,o.description,o.keywords,...o.departments.map(d=>TITLES[d])].join(" ")).includes(w)));
  return sort.value==="name"?matches.sort((a,b)=>a.title.localeCompare(b.title)):matches;
}
function priceMatch(p){
  if(price.value==="all")return true;if(currency(p)!=="USD")return false;
  const n=amount(p);if(n===null)return false;
  return {under25:n<25,"25to50":n>=25&&n<50,"50to100":n>=50&&n<100,"100to250":n>=100&&n<250,"250plus":n>=250}[price.value]??true;
}
function applyFilters(reset=true){
  if(reset)page=1;
  document.querySelectorAll("[data-niche]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.niche===category.value)));
  $("currentNicheTitle").textContent=TITLES[category.value]||"Discover products";
  if(status!=="ready"){
    if(matchingPartnerOffers().length){filtered=[];render();}
    else renderCatalogStatus();
    return;
  }
  const words=norm(search.value).split(" ").filter(Boolean);
  filtered=products.filter(p=>(category.value==="all"||p._niche===category.value)&&(brand.value==="all"||p._brand===brand.value)&&(subcategory.value==="all"||norm(p.subcategory)===subcategory.value)&&priceMatch(p)&&words.every(w=>p._search.includes(w)));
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
  const offers=matchingPartnerOffers(), total=filtered.length+offers.length, totalPages=Math.max(1,Math.ceil(total/PER_PAGE));
  page=Math.min(Math.max(1,page),totalPages);
  const counts=[];
  if(filtered.length||!offers.length)counts.push(filtered.length.toLocaleString()+" product"+(filtered.length===1?"":"s"));
  if(offers.length)counts.push(offers.length+(category.value==="travel"?" travel offer":" partner offer")+(offers.length===1?"":"s"));
  $("productCount").textContent=counts.join(" + ")+" available"+(status!=="ready"?" · catalog "+(status==="error"?"unavailable":"loading"):"");
  if(!total){
    $("rangeInfo").textContent="No matching listings";
    const e=make("div","empty-state");e.append(make("h3","","No matching listings yet"),make("p","","Try another department, a different search, or reset your filters."));
    const btn=make("button","subtle","Browse all products");btn.addEventListener("click",()=>resetFilters(false));e.append(btn);grid.append(e);$("pagination").hidden=true;return;
  }
  const start=(page-1)*PER_PAGE;
  const items=[...offers.map(o=>({partnerOffer:o})),...filtered];
  grid.append(...items.slice(start,start+PER_PAGE).map(p=>p.partnerOffer?partnerCard(p.partnerOffer):createCard(p)));
  $("rangeInfo").textContent="Showing "+(start+1)+"–"+Math.min(start+PER_PAGE,total)+" of "+total.toLocaleString();
  $("pagination").hidden=totalPages<=1;$("pageInfo").textContent="Page "+page+" of "+totalPages;
  $("previousButton").disabled=page<=1;$("nextButton").disabled=page>=totalPages;
}
function updateBrandOptions(){
  const map=new Map();for(const p of products){if(category.value==="all"||p._niche===category.value)map.set(p._brand,brandName(p));}
  for(const o of PARTNER_OFFERS){if(category.value==="all"||o.departments.includes(category.value))map.set(o.id,o.brand);}
  const selected=brand.value;
  brand.replaceChildren(new Option("All brands","all"),...[...map].sort((a,b)=>a[1].localeCompare(b[1])).map(([key,name])=>new Option(name,key)));
  brand.value=map.has(selected)?selected:"all";
}
function updateSubcategoryOptions(reset=false){
  const selected=reset?"all":subcategory.value,map=new Map();
  if(category.value!=="all"){
    for(const p of products){
      if(p._niche!==category.value||(brand.value!=="all"&&brand.value!==p._brand))continue;
      const label=String(p.subcategory||"").trim(), key=norm(label);
      if(key&&key!=="uncategorized"&&key!=="all")map.set(key,label);
    }
  }
  subcategory.replaceChildren(new Option("All subcategories","all"),...[...map].sort((a,b)=>a[1].localeCompare(b[1])).map(([key,label])=>new Option(label,key)));
  subcategory.value=map.has(selected)?selected:"all";
  subcategory.disabled=!map.size;
}
function resetFilters(scroll=false){search.value="";category.value="all";price.value="all";sort.value="featured";updateBrandOptions();brand.value="all";updateSubcategoryOptions(true);applyFilters();if(scroll)scrollProducts();}
function scrollProducts(){ $("products").scrollIntoView({behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth"}); }
function selectNiche(n){if(!TITLES[n])return;category.value=n;search.value="";price.value="all";brand.value="all";updateBrandOptions();updateSubcategoryOptions(true);applyFilters();scrollProducts();}
function updateDepartments(){
  const buckets=new Map();for(const p of featuredOrder(products)){if(!buckets.has(p._niche))buckets.set(p._niche,[]);buckets.get(p._niche).push(p);}
  for(const node of document.querySelectorAll("[data-dept-count]")){
    const key=node.dataset.deptCount,n=buckets.get(key)?.length||0;
    const offerCount=PARTNER_OFFERS.filter(o=>o.departments.includes(key)).length;
    const parts=[];
    if(n)parts.push(n.toLocaleString()+" product"+(n===1?"":"s"));
    if(offerCount)parts.push(offerCount+(key==="travel"?" travel offer":" partner offer")+(offerCount===1?"":"s"));
    node.textContent=parts.join(" + ")||(status==="ready"?"No listings yet":"Catalog unavailable");
  }
  for(const img of document.querySelectorAll("[data-dept-image]")){
    const items=buckets.get(img.dataset.deptImage)||[], item=items.find(p=>!isAccessory(p)&&safeURL(p.image_url,true))||items.find(p=>safeURL(p.image_url,true));
    img.addEventListener("error",()=>{img.removeAttribute("src");},{once:true});
    if(item)img.src=safeURL(item.image_url,true);
  }
  const counts=new Map();for(const p of products){const v=counts.get(p._brand)||{name:brandName(p),count:0,partner:false};v.count++;counts.set(p._brand,v);}
  for(const o of PARTNER_OFFERS){const v=counts.get(o.id)||{name:o.brand,count:0};v.name=o.brand;v.partner=true;counts.set(o.id,v);}
  const tiles=$("brandTiles");tiles.replaceChildren();
  for(const [key,{name,count,partner}] of [...counts].sort((a,b)=>b[1].count-a[1].count||a[1].name.localeCompare(b[1].name))){
    const button=make("button","brand-tile",name),parts=[];
    if(count)parts.push(count.toLocaleString()+" products");
    if(partner)parts.push("Partner offer");
    button.append(make("small","",parts.join(" + ")));
    button.addEventListener("click",()=>{resetFilters();brand.value=key;applyFilters();scrollProducts();});
    tiles.append(button);
  }
}
function renderCatalogStatus(){
  $("pagination").hidden=true;
  if(status==="loading"){
    $("productGrid").setAttribute("aria-busy","true");$("productGrid").replaceChildren(make("div","loading-message","Loading our product catalog…"));$("productCount").textContent="Loading products…";$("rangeInfo").textContent="Fetching listings";return;
  }
  $("productCount").textContent="Catalog temporarily unavailable";$("rangeInfo").textContent="Please try again";$("productGrid").setAttribute("aria-busy","false");
  const e=make("div","empty-state");e.append(make("h3","","We couldn’t load the catalog"),make("p","","Check your internet connection and retry. Direct partner offers are still available. Select a department or brand to browse them."));
  const retry=make("button","primary","Retry loading products");retry.addEventListener("click",loadProducts);e.append(retry);$("productGrid").replaceChildren(e);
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
    products=dedupe(rows);status="ready";updateBrandOptions();updateSubcategoryOptions();updateDepartments();applyFilters();
  }catch(err){
    if(token!==loadGeneration)return;
    console.error("ZOE catalog:",err.message);
    status="error";updateBrandOptions();updateSubcategoryOptions();updateDepartments();applyFilters();
  }
}
document.querySelectorAll("[data-niche]").forEach(b=>b.addEventListener("click",()=>selectNiche(b.dataset.niche)));
$("toggleDepartments").addEventListener("click",()=>{const expanded=$("toggleDepartments").getAttribute("aria-expanded")!=="true";$("toggleDepartments").setAttribute("aria-expanded",String(expanded));$("toggleDepartments").innerHTML=expanded?'Fewer departments <span aria-hidden="true">−</span>':'All departments <span aria-hidden="true">+</span>';$("moreDepartments").hidden=!expanded;});
$("searchForm").addEventListener("submit",e=>{e.preventDefault();category.value="all";brand.value="all";price.value="all";updateBrandOptions();updateSubcategoryOptions(true);applyFilters();scrollProducts();});
search.addEventListener("input",()=>applyFilters());
category.addEventListener("change",()=>{brand.value="all";updateBrandOptions();updateSubcategoryOptions(true);applyFilters();});
brand.addEventListener("change",()=>{updateSubcategoryOptions(true);applyFilters();});
[subcategory,price,sort].forEach(e=>e.addEventListener("change",()=>applyFilters()));
$("resetFilters").addEventListener("click",()=>resetFilters());
$("previousButton").addEventListener("click",()=>{if(page>1){page--;render();scrollProducts();}});
$("nextButton").addEventListener("click",()=>{page++;render();scrollProducts();});
$("year").textContent=new Date().getFullYear();
updateBrandOptions();
updateSubcategoryOptions();
updateDepartments();
loadProducts();
