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
 ["maternal","Maternal, newborn & pediatric care","♡","Maternity, newborn and pediatric equipment",/maternal|newborn|bassinet|birthing|breast pump|fetal|infant|ob\/gyn|pediatric/i],
 ["enteye","ENT, eye & specialty diagnostics","◉","Ear, eye and related diagnostic equipment",/audiomet|dermatoscop|ear irrigation|ent exam|ophthalm|otoscop|tympanomet|vision screener|woods light/i],
 ["general","General medical supplies & equipment","▤","Broad supplier categories, general accessories and equipment",/^medical supplies & equipment$|^general accessories$|^electromedical consumables$|^interface cables$|^power cords$|^filters$|^templates$/i],
 ["professional","Other professional & specialty supplies","▦","Additional medical equipment and specialty supplies",/.*/]
].map(([id,name,icon,description,re])=>({id,name,icon,description,re}));

const KNOWN_CATEGORIES={
  "monitoring": [
    "ABPM",
    "ABPM Accessories",
    "Blood Pressure Monitor Accessories",
    "Blood Pressure Monitors",
    "Body Position Sensors",
    "Calipers",
    "Chair Scales",
    "Diagnostic Equipment",
    "Diagnostic Set Accessories",
    "Diagnostic Sets",
    "ECG/EKG Machines",
    "ECG/EKG Supplies",
    "EEG Cup & Disc Electrodes",
    "EEG LTM & PSG Accessories",
    "EEG LTM & PSG Systems",
    "EMG EP Accessories",
    "EMG EP Systems",
    "EMG Needle Electrodes",
    "Evaluation and Measurement Tools",
    "Holter",
    "Holter Accessories",
    "IOM Parts",
    "IOM Systems",
    "Limb Movement Sensors",
    "Medical Scale Accessories",
    "Medical Scales",
    "Movement Sensors",
    "Nerve Stimulator Accessories",
    "Nerve Stimulators",
    "PT/INR Monitor Accessories",
    "PT/INR Monitors",
    "Patient Monitor Accessories",
    "Patient Monitoring",
    "Patient Monitors",
    "Pediatric Sensors",
    "Pinwheels",
    "Pressure Transducer Accessories",
    "Pulse Oximeter Accessories",
    "Pulse Oximeters",
    "Reflex Hammers",
    "Sphygmomanometer Accessories",
    "Sphygmomanometer Cuffs",
    "Sphygmomanometers",
    "Stethoscope Accessories",
    "Stethoscopes",
    "Stimulating Probes",
    "Stress Test System Accessories",
    "Stress Test Systems",
    "Subdermal Needle Electrodes",
    "Surface Electrodes",
    "Thermometer Accessories",
    "Thermometer Sheaths",
    "Thermometers",
    "Tuning Forks",
    "Vascular Doppler Accessories",
    "Vascular Dopplers",
    "Vital Signs Monitor Accessories",
    "Vital Signs Monitors"
  ],
  "personal": [
    "Adult Diapers",
    "Face Masks",
    "Face Shields",
    "Garments",
    "Glasses and Goggles",
    "Grooming Shears",
    "Hand Sanitizers",
    "Patient Apparel",
    "Personal Care",
    "Shoe Covers",
    "Tattoo Supplies"
  ],
  "wellness": [
    "Air Purification System Accessories",
    "Air Purification Systems",
    "Positioning Pillows"
  ],
  "lab": [
    "Alcohol and Nicotine Testing",
    "Antibody Tests",
    "Antigen Tests",
    "Blood Collection Tubes",
    "Blood Drawing Chairs",
    "Blood Gas Analyzers",
    "Blood Tests",
    "Cell Samplers",
    "Cytology Brushes",
    "Drugs of Abuse Cassettes",
    "Fecal Tests",
    "Industrial Hygiene",
    "Lab Hygiene",
    "Laboratory Accessories",
    "Laboratory Centrifuge Parts",
    "Laboratory Centrifuges",
    "Laboratory Differential Counters",
    "Laboratory Equipment",
    "Laboratory Incubators",
    "Laboratory Microscope Accessories",
    "Laboratory Microscopes",
    "Laboratory Mixer Parts",
    "Laboratory Mixers",
    "Phlebotomy Carts",
    "Spectrophotometer Cuvettes",
    "Spectrophotometer Filters",
    "Spectrophotometer Parts",
    "Spectrophotometer Software",
    "Spectrophotometers",
    "Urine Tests",
    "Water Purification System Accessories",
    "Water Purification Systems"
  ],
  "dental": [
    "Amalgam Carrier Accessories",
    "Amalgam Carriers",
    "Apical Elevators",
    "Bite Sticks",
    "Burnishers",
    "Carvers",
    "Cement Spatulas",
    "College Pliers",
    "Cord Packers",
    "Crown Removers",
    "Dental Accessories",
    "Dental Equipment",
    "Dental Suction System Accessories",
    "Excavators",
    "Explorers",
    "Extracting Forceps",
    "Filling Instruments",
    "Matrix Retainers and Bands",
    "Oral Care"
  ],
  "emergency": [
    "Ambulance Stretcher Accessories",
    "Ambulance Stretchers",
    "Backboards",
    "CPR Face Shields",
    "Crash Carts",
    "Defibrillator Accessories",
    "Defibrillators",
    "Emergency Supplies",
    "Extrication Devices",
    "Head Immobilizers",
    "Rescue Equipment",
    "Resuscitator Accessories",
    "Resuscitators",
    "Stair Chair Accessories",
    "Stair Chairs"
  ],
  "respiratory": [
    "Anesthesia Carts",
    "Anesthesia Machine Accessories",
    "Anesthesia Machines",
    "Capnometer Accessories",
    "Capnometers",
    "Flow Sensors",
    "Intubation Lights",
    "Intubators",
    "Laryngoscope Accessories",
    "Laryngoscope Blades",
    "Laryngoscope Handles",
    "Laryngoscope Lights",
    "Laryngoscope Sets",
    "Medical Air Compressor Accessories",
    "Medical Air Compressors",
    "Nasopharyngeal Airways",
    "Nebulizer Accessories",
    "Nebulizers",
    "Oral Airways",
    "Oxygen Cannulas\ufeff",
    "Oxygen Concentrator Accessories",
    "Oxygen Concentrators",
    "Oxygen Cylinder Accessories",
    "Oxygen Cylinders",
    "Oxygen Regulator Accessories",
    "Oxygen Regulators",
    "Piezo Effort Sensors",
    "Pulmonary Brushes",
    "RIP/Inductive Technology",
    "Respiratory & Anesthesia Equipment",
    "Sleep Lab Accessories",
    "Snore Sensors",
    "Spirometer Accessories",
    "Spirometers",
    "Thermal Flow Sensors",
    "ThermoCan Solution",
    "Tracheostomy Supplies",
    "Ventilator Accessories",
    "Ventilators"
  ],
  "surgery": [
    "Anoscopes",
    "Aspiration Accessories",
    "Aspiration Canisters",
    "Aspiration Cannulas",
    "Aspiration Handles",
    "Aspiration Tubing",
    "Aspirator Accessories",
    "Biliary Cannulae",
    "Biliary Dilation Balloons",
    "Biliary Stone Removal Balloons",
    "Biopsy Forceps",
    "Biopsy Punches",
    "Bulldog Clamps",
    "Cannula Accessories",
    "Cannula Cleaning",
    "Change-A-Tip Cauteries",
    "Clamps",
    "Cryosurgical Accessories",
    "Cryosurgical Systems",
    "Curettes",
    "Dilators",
    "Disposable Electrosurgical Electrodes",
    "Dissectors",
    "ENT Surgical Instruments",
    "Electrosurgical Accessories",
    "Electrosurgical Adapters",
    "Electrosurgical Electrodes",
    "Electrosurgical Footswitches",
    "Electrosurgical Forceps",
    "Electrosurgical Generators",
    "Electrosurgical Instruments",
    "Electrosurgical Pencils",
    "Electrosurgical Stands",
    "Endoscope Accessories",
    "Endoscope Cleaning Brushes",
    "Endoscopic Polypectomy",
    "Eye Surgery Stretcher Accessories",
    "Eye Surgery Stretchers",
    "Fat Grafting Accessories",
    "Forceps",
    "Gastric Drainage Aspirators",
    "General Use Aspirators",
    "Grounding Pads",
    "Headlight Accessories",
    "Headlights",
    "Hemostatic Forceps",
    "High Temperature Cauteries",
    "Insufflator Accessories",
    "Irrigation Pump Accessories",
    "Irrigation Pumps",
    "Knives",
    "Ligation Devices",
    "Liposuction Aspirator Accessories",
    "Liposuction Aspirators",
    "Loupes",
    "Low Temperature Cauteries",
    "Needle Holders",
    "Operating Table Accessories",
    "Operating Table Pads",
    "Operating Tables",
    "Patient Return Electrodes",
    "Pressure Cannulas",
    "RF Cannulas",
    "RF Electrodes",
    "RF Generators",
    "Ring Cutters",
    "Scalpels",
    "Scissors",
    "Smoke Evacuation Accessories",
    "Smoke Evacuation Systems",
    "Specula",
    "Suction Curettage",
    "Suction Regulator Accessories",
    "Suction Regulators",
    "Surgery Light Accessories",
    "Surgery Lights",
    "Surgery Preparation",
    "Surgery Table Accessories",
    "Surgery Tables",
    "Surgical Aspirators",
    "Surgical Drapes",
    "Surgical Gloves",
    "Surgical Instruments & Supplies",
    "Surgical Masks",
    "Surgical Microscope Accessories",
    "Surgical Microscopes",
    "Thoracic Drainage Aspirators",
    "Tissue Forceps",
    "Urology Surgical Instruments",
    "Wire Twisters"
  ],
  "firstaid": [
    "Athletic Tape",
    "First Aid & Wound Care",
    "Surgical Tape",
    "Tourniquets",
    "Wound Care"
  ],
  "enteye": [
    "Audiometer Accessories",
    "Audiometers",
    "Dermatoscope Accessories",
    "Dermatoscopes",
    "ENT Exam Chairs",
    "Ear Irrigation Systems",
    "OAE System Accessories",
    "OAE Systems",
    "Ophthalmic Instruments",
    "Ophthalmic Light Accessories",
    "Ophthalmic Lights",
    "Ophthalmoscope Accessories",
    "Ophthalmoscopes",
    "Otoscope Accessories",
    "Otoscopes",
    "Throat Illuminator Accessories",
    "Throat Illuminators",
    "Transilluminators",
    "Tympanometers",
    "Vision Screener Accessories",
    "Vision Screeners",
    "Woods Light Accessories",
    "Woods Lights"
  ],
  "facility": [
    "Autoclave and Sterilizer Accessories",
    "Autoclaves and Sterilizers",
    "Buckets",
    "Canister & Liner Accessories",
    "Canisters & Liners",
    "Cassette Medication Carts",
    "Church Truck Accessories",
    "Church Trucks",
    "Classic Cart Line Accessories",
    "Cleaners & Disinfectants",
    "Clinical Furniture & Transport",
    "Desks",
    "Dispensers and Holders",
    "Drawer Dividers",
    "Dressing Table Accessories",
    "Dressing Tables",
    "Drying Cabinets",
    "Exam Gloves",
    "Exam Light Accessories",
    "Exam Lights",
    "Exam Table Accessories",
    "Exam Tables",
    "Hampers",
    "Handwashing Stations",
    "Hide-a-Bed/Sleeper Chair Mattresses",
    "Hospital Bed Accessories",
    "Hospital Bed Pads",
    "Hospital Beds",
    "Hygiene & Infection Control",
    "Isolation Carts",
    "Long-Term Care Bed Accessories",
    "Long-Term Care Bed Mattresses",
    "Long-Term Care Beds",
    "Medical Bags",
    "Medical Bin Carts",
    "Medical Cart Accessories",
    "Medical Carts",
    "Medical Lights",
    "Medical Storage",
    "Medical Storage Cart Accessories",
    "Medical Storage Carts",
    "Medical Waste Receptacle Accessories",
    "Medical Waste Receptacles",
    "Medication Carts",
    "Medicine Cabinets",
    "Mental Health and Seclusion Mattresses",
    "Mini Carts",
    "Mortuary Cot Accessories",
    "Mortuary Cots",
    "Office & Facility Supplies",
    "Office Chairs",
    "Organizers and Accessories",
    "Over Bed Tables",
    "Printer Accessories",
    "Printers",
    "Procedure Chair / Table Accessories",
    "Procedure Chairs / Tables",
    "Procedure and Treatment Carts",
    "Protective Equipment Covers",
    "Punch Card Cart Accessories",
    "Punch Card Carts",
    "Scope Storage Cabinets",
    "Showroom Truck Accessories",
    "Showroom Trucks",
    "Stool Accessories",
    "Stools",
    "Stretcher Chairs",
    "Stretcher Pads",
    "Treatment Cabinets",
    "Treatment Table Accessories",
    "Treatment Tables",
    "Ultrasonic Cleaner Accessories",
    "Ultrasonic Cleaners",
    "Unit Dose Box Carts",
    "Wood Look Accessories"
  ],
  "orthopedic": [
    "Awls",
    "Cast Cart Accessories",
    "Cast Carts",
    "Cast Saw Accessories",
    "Cast Saw Vacuums",
    "Cast Saws",
    "Cervical Collars",
    "Chisels",
    "Compression Garments",
    "Podiatry Chair Accessories",
    "Podiatry Chairs",
    "Splints",
    "Supports"
  ],
  "rehab": [
    "Balance Assessment System Accessories",
    "Balance Assessment Systems",
    "CPM Accessories",
    "CPM Units",
    "Diathermy Machine Accessories",
    "Diathermy Machines",
    "Electrical Muscle Stimulator Accessories",
    "Electrical Muscle Stimulators",
    "Exercise Equipment",
    "Hot and Cold Therapy",
    "Iontophoresis Devices",
    "Laser Therapy Accessories",
    "Laser Therapy Systems",
    "Massage Therapy Accessories",
    "Massage Therapy Machine Accessories",
    "Massage Therapy Machines",
    "Parallel Bars",
    "Phototherapy",
    "Phototherapy Accessories",
    "Physical Therapy Accessories",
    "TENS Stimulator Accessories",
    "TENS Stimulators",
    "Therapeutic Ultrasound Machine Accessories",
    "Therapeutic Ultrasound Machines",
    "Traction Accessories",
    "Traction Systems",
    "Traction Table Accessories",
    "Traction Tables",
    "Training Stairs",
    "Vascular Therapy Pump Accessories",
    "Vascular Therapy Pumps"
  ],
  "maternal": [
    "Bassinet and Newborn Crib Mattresses",
    "Birthing Beds",
    "Birthing Hospital Bed Pads",
    "Breast Pumps",
    "Cervical Dilators and Sounds",
    "Colposcope Accessories",
    "Colposcopes",
    "Crib and Youth Mattresses",
    "Fetal Doppler Accessories",
    "Fetal Dopplers",
    "Fetal Monitor Accessories",
    "Fetal Monitors",
    "Infant Care",
    "Infant Incubator Accessories",
    "Infant Incubators",
    "Infant Warmer Pads",
    "Infant Warmers",
    "OB/GYN Biopsy Instruments",
    "OB/GYN Disposable Accessories",
    "OB/GYN Stretcher Accessories",
    "OB/GYN Stretchers",
    "Pediatric Crib Stretchers",
    "Pediatric Graphics"
  ],
  "professional": [
    "Bladder Scanner Accessories",
    "Bladder Scanners",
    "Elevators",
    "Gastrointestinal Supplies",
    "Magnifier Accessories",
    "Magnifiers",
    "Patient Restraints",
    "Patient Warmer Accessories",
    "Patient Warmers"
  ],
  "imaging": [
    "Bone Sonometer Accessories",
    "Bone Sonometers",
    "Diagnostic Ultrasound Accessories",
    "Diagnostic Ultrasounds",
    "Fluoroscopy Stretchers",
    "Imaging Table Accessories",
    "Imaging Tables",
    "MR-Conditional Cart Accessories",
    "MR-Conditional Carts",
    "Medical Imaging",
    "Ultrasound Consumables",
    "X-Ray Table Pads",
    "X-Ray Trauma Stretchers"
  ],
  "infusion": [
    "Catheter Accessories",
    "Catheters",
    "Clinical Consumables",
    "Enteral Feeding Pumps",
    "Enteral Feeding Supplies",
    "Epidural Needles",
    "IV Administration",
    "IV Containers",
    "IV Needles",
    "IV Poles",
    "Infiltration Accessories",
    "Infiltration Cannulas",
    "Infiltration Connectors",
    "Infiltration Handles",
    "Infiltration Pumps",
    "Infiltration Tubing",
    "Infusion Pumps",
    "Injection Guns",
    "Patient Tubing",
    "Re-Injection Cannulas",
    "Sclerotherapy Needles",
    "Syringe Pumps",
    "Syringes",
    "TPN Accessories",
    "Tubing",
    "Urostomy Pouches"
  ],
  "general": [
    "Electromedical Consumables",
    "Filters",
    "General Accessories",
    "Interface Cables",
    "Medical Supplies & Equipment",
    "Power Cords",
    "Templates"
  ],
  "mobility": [
    "Fall Prevention Accessories",
    "Geri Chairs",
    "Mobility & Rehabilitation",
    "Patient Lift Accessories",
    "Patient Lifts",
    "Transport Chairs",
    "Transport Stretcher Accessories",
    "Transport Stretchers",
    "Wheelchair Accessories",
    "Wheelchairs"
  ],
  "diabetes": [
    "Glucose Monitoring Supplies",
    "Glucose Monitors",
    "Lancets"
  ],
  "bath": [
    "Shower Chairs"
  ]
};
const CATEGORY_MAP=new Map(Object.entries(KNOWN_CATEGORIES).flatMap(([group,labels])=>labels.map(label=>[label,group])));
const $=id=>document.getElementById(id);
const state={group:"all",page:1,next:false,rows:[],facetRows:[],facetsReady:false,facetComplete:false,total:null,controller:null,request:0,timer:null};
const els={search:$("query"),group:$("groupSelect"),sub:$("subSelect"),price:$("price"),audience:$("audience"),stock:$("stock"),sort:$("sort"),grid:$("productGrid")};
const names=new Map(GROUPS.map(g=>[g.id,g.name]));
function make(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e;}
function asGroup(label){return CATEGORY_MAP.get(label)||GROUPS.find(g=>g.re.test(label||""))?.id||"professional";}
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
function visibleCount(group){return labelsFor(group).reduce((a,r)=>a+(Number(r.count)||0),0);}
function hasGroup(group){return state.facetsReady&&labelsFor(group).length>0;}
function departmentLabel(group){if(!state.facetsReady)return "Loading…";if(!state.facetComplete)return hasGroup(group)?"Browse listings · count unavailable":"Count unavailable";const n=visibleCount(group);return n?n.toLocaleString()+" listings":"Not yet stocked";}

function setupDepartments(){
 const grid=$("departmentGrid");grid.replaceChildren();
 for(const g of GROUPS){
  const n=visibleCount(g.id),b=make("button","dept");b.type="button";b.dataset.group=g.id;
  b.setAttribute("aria-pressed",String(state.group===g.id));b.setAttribute("aria-label",g.name);
  b.disabled=!hasGroup(g.id);
  const icon=make("span","dept-letter",g.icon);icon.setAttribute("aria-hidden","true");
  const content=make("span");content.append(make("strong","",g.name),make("small","",departmentLabel(g.id)));
  b.append(icon,content);b.addEventListener("click",()=>chooseGroup(g.id));grid.append(b);
 }
}
function updateOptions(){
 const group=state.group;
 els.group.replaceChildren(new Option("All medical supplies","all"));
 for(const g of GROUPS){const option=new Option(g.name,g.id);option.disabled=!hasGroup(g.id);els.group.append(option);}
 els.group.value=group;
 const old=els.sub.value;
 const opts=labelsFor(group).sort((a,b)=>a.label.localeCompare(b.label));
 els.sub.replaceChildren(new Option("All subcategories","all"),...opts.map(r=>new Option(r.label,r.key)));
 els.sub.value=opts.some(r=>r.key===old)?old:"all";
 els.sub.disabled=!opts.length;
 document.querySelectorAll("[data-group]").forEach(b=>{
  b.setAttribute("aria-pressed",String(b.dataset.group===group));
  if(b.dataset.group!=="all")b.disabled=!hasGroup(b.dataset.group);
 });
}
async function loadFacets(){
 try {
  const r=await fetch(BASE+"/rest/v1/rpc/zoe_medical_facets",{headers:HEADERS});
  if(!r.ok)throw Error("Facet HTTP "+r.status);
  const f=await r.json();if(!f||!Array.isArray(f.subcategories))throw Error("Unexpected facet response");
  state.facetRows=f.subcategories.filter(x=>x.key).map(x=>({key:String(x.key),label:String(x.label||x.key),group:asGroup(String(x.key)),count:Number(x.count)||0}));
  state.facetsReady=true;state.total=Number(f.total)||0;
  state.facetComplete=state.facetRows.reduce((sum,row)=>sum+row.count,0)===state.total;
  $("departmentStatus").textContent=state.facetComplete?"":"Some category counts are incomplete. Browse or search for products directly.";
 }catch(e){
  state.facetRows=[...CATEGORY_MAP].map(([key,group])=>({key,label:key,group,count:0}));
  state.facetsReady=true;state.facetComplete=false;state.total=null;
  $("departmentStatus").textContent="Live department totals are temporarily unavailable. You can still browse the last verified category list or search all supplies.";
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
 const order=els.sort.value==="priceAsc"?"price.asc.nullslast,":els.sort.value==="priceDesc"?"price.desc.nullslast,":els.sort.value==="category"?"subcategory.asc,":"";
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
 info.append(make("span","maker",manufacturer),make("h3","product-title",String(p.title)));
 if(p.subcategory)info.append(make("span","product-price-note",String(p.subcategory)));
 info.append(make("div","product-price",money(p)),make("span","product-price-note","Retailer price · may change"));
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
  state.status="error";$("catalogCount").textContent="Catalog temporarily unavailable";
  empty("We couldn’t load the medical catalog",state.group!=="all"&&els.sub.value==="all"?"Try selecting a specific subcategory above, or retry the department.":"Please retry in a moment.","retry");
 }
}
function scrollCatalog(){ $("catalog").scrollIntoView({behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth"}); }
function chooseGroup(group){
 if(group!=="all"&&!hasGroup(group))return;
 clearTimeout(state.timer);state.group=group;els.search.value="";els.sub.value="all";els.price.value="all";els.audience.value="all";els.stock.value="all";els.sort.value=group==="all"?"name":"category";setupDepartments();updateOptions();loadPage();scrollCatalog();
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
