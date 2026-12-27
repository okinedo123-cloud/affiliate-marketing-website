"use strict";
// Public read-only browser connection. Never use a service-role secret here.
const BASE="https://mjetwdjwucymmmrgzwcr.supabase.co";
const KEY="sb_publishable_agC9QXDTsSnQ2wooArot0Q_meElOOkY";
const HEADERS={apikey:KEY,Accept:"application/json"};
const PAGE=24;
const FIELDS="title,brand,merchant,subcategory,image_url,price,currency,affiliate_url,availability,shop_condition,shop_audience,network,external_id";
const GROUPS=[
 ["diabetes","Diabetes care","◈","Glucose monitoring and diabetic care accessories",/diabet|glucose|test strip|lancet/i],
 ["mobility","Mobility aids","↔","Wheelchairs, walking aids and accessories",/wheelchair|rollator|walker|walking|\bcane\b|crutch|mobility/i],
 ["bath","Bathroom safety","≋","Shower chairs, bath seats and safety aids",/shower|bathroom|bath bench|bath seat|grab bar|commode/i],
 ["firstaid","First aid & wound care","✚","Bandages, wound dressings and first aid",/first aid|bandage|gauze|wound|dressing/i],
 ["orthopedic","Orthopedic supplies","◇","Supports, braces and compression garments",/orthoped|splint|compression|brace|orthotic/i],
 ["monitoring","Home & patient monitoring","+","Blood pressure monitors, thermometers and monitoring",/blood pressure|sphygmomanometer|thermometer|pulse oximeter|health monitor|patient monitor|stethoscope|medical scale|bathroom scale|\bscales?\b/i],
 ["respiratory","Respiratory & anesthesia","≈","Respiratory equipment, oxygen and anesthesia supplies",/respiratory|anesthe|oxygen|ventilat|nebuliz|cpap|bipap|airway|breathing/i],
 ["surgery","Surgical & procedure supplies","✛","Surgical instruments and procedure equipment",/surgic|operating room|endoscop|laparoscop|suture|electrosurg|instrument|cauter/i],
 ["lab","Laboratory & diagnostics","◉","Laboratory, testing and specimen equipment",/laborator|diagnostic|specimen|centrifug|microscope|reagent|phlebotom|blood collection|analy[sz]er/i],
 ["imaging","Imaging & radiology","▧","Ultrasound, imaging and radiology equipment",/imaging|radiolog|ultrasound|x.?ray|mammogra|ct scan|\bmri\b/i],
 ["dental","Dental supplies","◇","Dental and oral care equipment",/dental|orthodont|endodont/i],
 ["infusion","Infusion & clinical supplies","⊕","Infusion, injection and clinical consumables",/infusion|catheter|syringe|needle|intravenous|dialysis|\biv\b|hypodermic/i],
 ["emergency","Emergency & critical care","✚","Emergency and critical care equipment",/emergency|defibrillat|resuscitat|crash cart|critical care|\bems\b/i],
 ["rehab","Rehabilitation & therapy","∿","Physical therapy and exercise supplies",/rehab|therapy|exercise|fitness|resistance band|hot and cold|ice pack|cold pack|heat pack/i],
 ["personal","Personal care","✳","Hygiene, grooming and everyday personal care",/personal care|hand sanitizer|hand soap|skin care|oral care|groom|hygiene/i],
 ["facility","Facility furniture & supplies","▦","Furniture, storage and infection control",/office|facility|hamper|dispenser|paper towel|cabinet|medical storage|stool|furniture|infection control|hospital bed|exam table|glove|protective equipment/i],
 ["wellness","Everyday wellness","✧","General wellness and comfort supplies",/wellness|comfort|home care|pillow|cushion/i],
 ["professional","Other professional & specialty supplies","▦","Additional medical equipment and specialty supplies",/.*/]
].map(([id,name,icon,description,re])=>({id,name,icon,description,re}));
const $=id=>document.getElementById(id);
const state={group:"all",page:1,next:false,rows:[],facetRows:[],facetsReady:false,facetComplete:false,total:null,controller:null,request:0,timer:null};
const els={search:$("query"),group:$("groupSelect"),sub:$("subSelect"),price:$("price"),audience:$("audience"),stock:$("stock"),sort:$("sort"),grid:$("productGrid")};
const names=new Map(GROUPS.map(g=>[g.id,g.name]));
function make(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e;}
function asGroup(label){return GROUPS.find(g=>g.re.test(label||""))?.id||"professional";}
function linkOK(value){try{const u=new URL(value);return u.protocol==="https:"&&u.hostname==="mfimedical.sjv.io"&&!u.username&&!u.password?u.href:"";}catch{return "";}}
function imageOK(value){try{const u=new URL(value);return u.protocol==="https:"&&!u.username&&!u.password?u.href:"";}catch{return "";}}
function money(p){const n=Number(p.price);if(p.price==null||p.price===""||!Number.isFinite(n)||n<0)return "See retailer";try{return new Intl.NumberFormat("en-US",{style:"currency",currency:p.currency||"USD"}).format(n);}catch{return "See retailer";}}
function baseParams(limit,offset=0){
 return new URLSearchParams({select:FIELDS,is_active:"eq.true",shop_blocked:"eq.false",shop_retailer:"eq.mfi-medical",limit:String(limit),offset:String(offset)});
}
function quoteIn(values){return "in.("+values.map(v=>JSON.stringify(String(v))).join(",")+")";}
function endpoint(q){return BASE+"/rest/v1/products?"+q.toString();}
async function rowsFor(q,signal){const r=await fetch(endpoint(q),{headers:HEADERS,signal});if(!r.ok)throw Error("Catalog HTTP "+r.status);const rows=await r.json();if(!Array.isArray(rows))throw Error("Unexpected catalog response");return rows;}
function labelsFor(group){return state.facetRows.filter(r=>group==="all"||r.group===group);}
function visibleCount(group){return labelsFor(group).reduce((a,r)=>a+r.count,0);}
function setupDepartments(){
 const grid=$("departmentGrid");grid.replaceChildren();
 for(const g of GROUPS){
  const n=visibleCount(g.id),b=make("button","dept");b.type="button";b.dataset.group=g.id;
  b.setAttribute("aria-pressed",String(state.group===g.id));b.setAttribute("aria-label",g.name);
  b.disabled=!state.facetsReady||n===0;
  const icon=make("span","dept-letter",g.icon);icon.setAttribute("aria-hidden","true");
  const content=make("span");content.append(make("strong","",g.name),make("small","",state.facetsReady?(n?n.toLocaleString()+" listings":state.facetComplete?"Not yet stocked":"Count unavailable"):"Loading…"));
  b.append(icon,content);b.addEventListener("click",()=>chooseGroup(g.id));grid.append(b);
 }
}
function updateOptions(){
 const group=state.group;
 els.group.replaceChildren(new Option("All medical supplies","all"));
 for(const g of GROUPS){const option=new Option(g.name,g.id);option.disabled=!state.facetsReady||visibleCount(g.id)===0;els.group.append(option);}
 els.group.value=group;
 const old=els.sub.value;
 const opts=labelsFor(group).sort((a,b)=>a.label.localeCompare(b.label));
 els.sub.replaceChildren(new Option("All subcategories","all"),...opts.map(r=>new Option(r.label,r.key)));
 els.sub.value=opts.some(r=>r.key===old)?old:"all";
 els.sub.disabled=!opts.length;
 document.querySelectorAll("[data-group]").forEach(b=>{
  b.setAttribute("aria-pressed",String(b.dataset.group===group));
  if(b.dataset.group!=="all")b.disabled=!state.facetsReady||visibleCount(b.dataset.group)===0;
 });
}
async function loadFacets(){
 try {
  const r=await fetch(BASE+"/rest/v1/rpc/zoe_medical_facets",{headers:HEADERS});
  if(!r.ok)throw Error("Facet HTTP "+r.status);
  const f=await r.json();if(!f||!Array.isArray(f.subcategories))throw Error("Unexpected facet response");
  state.facetRows=f.subcategories.filter(x=>x.key).map(x=>({key:String(x.key),label:String(x.label||x.key),group:asGroup(String(x.key)),count:Number(x.count)||0}));
  state.facetsReady=true;state.facetComplete=true;state.total=Number(f.total)||0;
  $("departmentStatus").textContent="";
 }catch(e){
  state.facetsReady=false;state.facetComplete=false;state.total=null;
  $("departmentStatus").textContent="Department totals are temporarily unavailable. You can still search all supplies.";
 }
 setupDepartments();updateOptions();renderLabels();
}
function filterParams(){
 const q=baseParams(PAGE+1,(state.page-1)*PAGE);
 if(els.sub.value!=="all")q.set("subcategory","eq."+els.sub.value);
 else if(state.group!=="all"){
  const names=labelsFor(state.group).map(x=>x.key);
  if(!names.length)return null;
  q.set("subcategory",quoteIn(names));
 }
 const words=els.search.value.trim().slice(0,180);
 if(words)q.set("shop_search","wfts(simple)."+words);
 const ranges={under25:["lt.25"],"25to100":["gte.25","lt.100"],"100to250":["gte.100","lt.250"],"250plus":["gte.250"]};
 for(const v of ranges[els.price.value]||[])q.append("price",v);
 q.set("currency","eq.USD");
 if(els.audience.value==="consumer")q.set("or","(shop_audience.eq.consumer,shop_audience.is.null)");
 else if(els.audience.value!=="all")q.set("shop_audience","eq."+els.audience.value);
 if(els.stock.value!=="all")q.set("availability","eq."+els.stock.value);
 const order=els.sort.value==="priceAsc"?"price.asc.nullslast,":els.sort.value==="priceDesc"?"price.desc.nullslast,":"";
 q.set("order",order+"title.asc,network.asc,external_id.asc");
 return q;
}
function cachedCount(){
 if(!state.facetComplete||els.search.value.trim()||els.price.value!=="all"||els.audience.value!=="all"||els.stock.value!=="all")return null;
 if(els.sub.value!=="all")return state.facetRows.find(r=>r.key===els.sub.value)?.count??null;
 if(state.group==="all")return state.total;
 return visibleCount(state.group);
}
function renderLabels(){
 let count=cachedCount();
 if(count===0&&state.rows.length){count=null;$("departmentStatus").textContent="Department totals are awaiting refresh. All supplies are still browsable.";}
 if(state.status==="ready"){
  $("catalogCount").textContent=count===null?state.rows.length+" products on this page":count.toLocaleString()+" catalog products";
  $("rangeInfo").textContent=state.rows.length?"Showing "+((state.page-1)*PAGE+1)+"–"+((state.page-1)*PAGE+state.rows.length):"No matching listings";
 }
}
function productCard(p){
 const a=linkOK(p.affiliate_url);if(!a||!p.title)return null;
 const card=make("article","product-card"),imgBox=make("div","product-img"),u=imageOK(p.image_url);
 if(u){const img=make("img");img.src=u;img.alt=String(p.title);img.loading="lazy";img.decoding="async";img.addEventListener("error",()=>imgBox.replaceChildren(make("small","subtle","Image unavailable")),{once:true});imgBox.append(img);}else imgBox.textContent="Image unavailable";
 const info=make("div","product-info");
 const manufacturer=p.brand&&p.brand!=="MFI Medical"?String(p.brand)+" · MFI Medical":"MFI Medical";
 info.append(make("span","maker",manufacturer),make("h3","product-title",String(p.title)),make("div","product-price",money(p)),make("span","product-price-note","Retailer price · may change"));
 const stock=String(p.availability||"").toLowerCase().replace(/[^a-z]/g,"");
 const soldOut=stock==="outofstock",eligible=p.shop_audience==="eligibility",professional=p.shop_audience==="professional";
 info.append(make("span","listing-state "+(soldOut?"stock-out":"stock-neutral"),soldOut?"Out of stock":stock==="instock"?"In stock":"Check availability with retailer"));
 if(p.shop_condition)info.append(make("span","listing-state stock-neutral",String(p.shop_condition)));
 if(eligible)info.append(make("span","listing-state eligibility","Eligibility check · confirm with retailer"));
 else if(professional)info.append(make("span","listing-state professional","Professional equipment · confirm intended use"));
 const btn=make("a","product-link",eligible?"Check eligibility at retailer":soldOut?"Check availability":professional?"View professional listing":"View at retailer");btn.href=a;btn.target="_blank";btn.rel="sponsored nofollow noopener noreferrer";btn.setAttribute("aria-label","View "+p.title+" at MFI Medical (affiliate link)");btn.append(make("span","","↗"));info.append(btn);card.append(imgBox,info);return card;
}
function empty(message,description,retryButton){
 els.grid.replaceChildren();const e=make("div","empty");e.append(make("strong","",message),make("div","",description));
 if(retryButton){const b=make("button","primary",retryButton==="retry"?"Retry loading products":"Browse all medical supplies");b.addEventListener("click",()=>retryButton==="retry"?loadPage():reset());e.append(b);}
 els.grid.append(e);els.grid.setAttribute("aria-busy","false");
}
async function loadPage(resetPage=true){
 if(resetPage)state.page=1;
 const token=++state.request;
 if(state.controller)state.controller.abort();state.controller=new AbortController();
 state.status="loading";$("catalogTitle").textContent=names.get(state.group)||"All medical supplies";$("catalogCount").textContent="Loading catalog…";$("rangeInfo").textContent="";$("pagination").hidden=true;
 els.grid.setAttribute("aria-busy","true");els.grid.replaceChildren(make("div","empty","Loading medical supplies…"));
 try{
  const q=filterParams(),rows=q?await rowsFor(q,state.controller.signal):[];
  if(token!==state.request)return;
  state.next=rows.length>PAGE;state.rows=rows.slice(0,PAGE);
  if(!state.rows.length&&state.page>1){state.page=1;return loadPage(false);}
  state.status="ready";els.grid.replaceChildren();els.grid.setAttribute("aria-busy","false");
  if(!state.rows.length){empty("No matching supplies","Try another department or search term.","reset");renderLabels();return;}
  const cards=state.rows.map(productCard).filter(Boolean);els.grid.append(...cards);
  if(!cards.length)empty("No available listings","Try another department.","reset");
  renderLabels();
  $("pagination").hidden=state.page===1&&!state.next;$("prev").disabled=state.page===1;$("next").disabled=!state.next;$("pageInfo").textContent="Page "+state.page;
 }catch(e){
  if(token!==state.request||e.name==="AbortError")return;
  state.status="error";$("catalogCount").textContent="Catalog temporarily unavailable";empty("We couldn’t load the medical catalog","Please retry in a moment.","retry");
 }
}
function scrollCatalog(){ $("catalog").scrollIntoView({behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth"}); }
function chooseGroup(group){
 if(group!=="all"&&(!state.facetsReady||!visibleCount(group)))return;
 clearTimeout(state.timer);state.group=group;els.search.value="";els.sub.value="all";els.price.value="all";els.audience.value="all";els.stock.value="all";setupDepartments();updateOptions();loadPage();scrollCatalog();
}
function reset(){clearTimeout(state.timer);state.group="all";els.search.value="";els.price.value="all";els.audience.value="all";els.stock.value="all";els.sub.value="all";els.sort.value="name";setupDepartments();updateOptions();loadPage();}
async function featured(){
 const sets=[["Blood Pressure Monitors","Thermometers","Pulse Oximeters"],["Shower Chairs","Grab Bars","Personal Care"],["Walkers","Wheelchairs","Rollators","Office Chairs"]];
 const picks=await Promise.allSettled(sets.map(async values=>{
  const q=baseParams(1);q.set("availability","eq.InStock");q.set("or","(shop_audience.eq.consumer,shop_audience.is.null)");q.set("subcategory",quoteIn(values));q.set("image_url","not.is.null");q.set("order","title.asc,network.asc,external_id.asc");
  const rows=await rowsFor(q);return rows[0];
 }));
 const items=picks.filter(r=>r.status==="fulfilled"&&r.value&&linkOK(r.value.affiliate_url)&&imageOK(r.value.image_url)).map(r=>r.value);
 if(!items.length)return;
 const hero=$("heroItems");hero.replaceChildren();hero.style.gridTemplateColumns="repeat("+items.length+",minmax(0,1fr))";
 for(const p of items){
  const a=make("a","hero-product"),img=make("img");a.href=linkOK(p.affiliate_url);a.target="_blank";a.rel="sponsored nofollow noopener noreferrer";img.src=imageOK(p.image_url);img.alt=String(p.title);img.decoding="async";
  img.addEventListener("error",()=>img.remove(),{once:true});
  a.append(img,make("strong","",String(p.title)),make("small","",money(p)));hero.append(a);
 }
}
document.querySelectorAll("[data-group]").forEach(b=>b.addEventListener("click",()=>chooseGroup(b.dataset.group)));
$("topSearch").addEventListener("submit",e=>{e.preventDefault();clearTimeout(state.timer);state.group="all";els.sub.value="all";updateOptions();loadPage();scrollCatalog();});
els.search.addEventListener("input",()=>{clearTimeout(state.timer);state.timer=setTimeout(()=>loadPage(),300);});
els.group.addEventListener("change",()=>chooseGroup(els.group.value));
[els.sub,els.price,els.audience,els.stock,els.sort].forEach(el=>el.addEventListener("change",()=>loadPage()));
$("reset").addEventListener("click",reset);
$("prev").addEventListener("click",()=>{if(state.page>1){state.page--;loadPage(false);scrollCatalog();}});
$("next").addEventListener("click",()=>{if(state.next){state.page++;loadPage(false);scrollCatalog();}});
$("year").textContent=new Date().getFullYear();
setupDepartments();updateOptions();loadPage();loadFacets();featured();
