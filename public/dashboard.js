"use strict";
const el = id => document.getElementById(id);
function node(tag, text, cls) {
  const item = document.createElement(tag);
  if (text != null) item.textContent = text;
  if (cls) item.className = cls;
  return item;
}
function loadMap(name) {
  const value = JSON.parse(localStorage.getItem("budgetbrain." + name) || "{}");
  return Object.assign(Object.create(null), value);
}
let config, file, csvText, report, advice, stale = false, busy = false, chart;
let corrections, known, active = "Overview";
const sections = ["Overview","Categories","Trends","Forecast","Advice","Raw data"];
const money = n => new Intl.NumberFormat(undefined,{style:"currency",currency:config.currency}).format(n);
const percent = n => n == null ? "—" : n.toFixed(1) + "%";
function message(text) { el("error").textContent = text; el("error").hidden = !text; }
async function task(step, work) {
  if (busy) return;
  busy = true; message(""); el("status").textContent = step;
  el("controls").disabled = true; el("panel").inert = true;
  try { await work(); } catch (e) { message(e.message || "Request failed. Please retry."); }
  finally { busy = false; el("status").textContent = ""; el("controls").disabled = !config; el("panel").inert = false; }
}
async function api(path, options = {}) {
  const res = await fetch(path, options);
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(typeof data.detail === "string" ? data.detail : "Request failed. Try a smaller statement or retry.");
  }
  return res.json();
}
function headers() { return el("code").value ? {"X-Access-Code":el("code").value} : {}; }
function persist(name, data) { localStorage.setItem("budgetbrain." + name, JSON.stringify(data)); }
async function analyze(refresh) {
  if (!file) throw new Error("Choose a transaction CSV or use the sample data.");
  const form = new FormData(), budgets = {};
  for (const input of el("budgets").querySelectorAll("input")) {
    if (!input.validity.valid) throw new Error("Enter a nonnegative budget.");
    if (input.valueAsNumber > 0) budgets[input.dataset.category] = input.valueAsNumber;
  }
  form.set("file", new Blob([csvText],{type:"text/csv"}), file.name);
  form.set("budgets", JSON.stringify(budgets)); form.set("corrections", JSON.stringify(corrections));
  form.set("known_categories", JSON.stringify(known)); form.set("month_first", el("month").checked);
  form.set("allow_llm", !refresh);
  report = await api("/api/analyze",{method:"POST", headers:headers(), body:form});
  Object.assign(known,report.new_categories); persist("known",known);
  stale = !!advice; render();
}
async function selectFile(next) {
  if (!next || !next.name.toLowerCase().endsWith(".csv")) throw new Error("Choose a .csv file.");
  if (next.size > 3000000) throw new Error("CSV exceeds 3 MB. Export a shorter date range.");
  let text;
  try { text = new TextDecoder("utf-8",{fatal:true}).decode(await next.arrayBuffer()); }
  catch { throw new Error("Export the statement as UTF-8 CSV."); }
  file = next; csvText = text; report = advice = null; stale = false; render();
}
function sample() {
  return task("Analyzing sample statement…", async () => {
    const res = await fetch("/sample_transactions.csv");
    if (!res.ok) throw new Error("The sample file could not be loaded.");
    await selectFile(new File([await res.blob()],"sample_transactions.csv"));
    el("file").value = ""; await analyze(false);
  });
}
function button(text, action) {
  const b = node("button",text); b.onclick = action; return b;
}
function table(title, heads, rows) {
  const panel = el("panel"), wrap = node("div",null,"scroll"), t = node("table");
  if (title) panel.append(node("h2",title));
  const head = t.createTHead().insertRow();
  heads.forEach(h => head.append(node("th",h)));
  const body = t.createTBody();
  for (const cells of rows) {
    const row = body.insertRow();
    for (const cell of cells) row.insertCell().append(cell instanceof Node ? cell : String(cell));
  }
  wrap.append(t); panel.append(wrap);
}
function plot(type, labels, sets) {
  if (!window.Chart || !labels.length) return;
  const wrap = node("div",null,"chart"), canvas = node("canvas"); wrap.append(canvas); el("panel").append(wrap);
  chart = new Chart(canvas,{type,data:{labels,datasets:sets},options:{responsive:true,maintainAspectRatio:false,
    plugins:{legend:{display:sets.length > 1}},scales:{y:{beginAtZero:true}}}});
}
function months(a) {
  plot("line",a.monthly.map(m=>m.month),["income","spending"].map((k,i)=>({
    label:i?"Spending":"Income",data:a.monthly.map(m=>m[k]),borderColor:i?"#bc7758":"#569a75",tension:.2})));
}
function rawSelect(t) {
  const select = node("select"); select.setAttribute("aria-label","Category for " + t.merchant);
  config.categories.forEach(c=>select.add(new Option(c,c,false,c===t.category)));
  select.onchange = () => task("Applying merchant correction…",async()=>{
    corrections[t.merchant_key] = select.value; persist("corrections",corrections);
    await analyze(true);
  });
  return select;
}
function render() {
  chart?.destroy(); chart = null;
  const p = el("panel"); p.replaceChildren(); el("warnings").replaceChildren();
  for (const b of el("tabs").children) b.setAttribute("aria-current",String(b.textContent===active));
  if (!report) {
    const empty = node("div",null,"empty"); empty.append(node("h2","Analyze a statement"),
      node("p","Choose your CSV and run analysis, or explore four months of fictional transactions."),
      button("Use sample data",sample)); p.append(empty); return;
  }
  report.warnings.forEach(w=>el("warnings").append(node("p",w)));
  const a = report.analysis;
  if (active === "Overview") {
    p.append(node("h2","Statement summary")); const cards=node("div",null,"stats");
    for (const [name,value] of [["Income",money(a.total_income)],["Spending",money(a.total_spending)],
      ["Net",money(a.net)],["Savings rate",percent(a.savings_rate)]]) {
      const card=node("div",null,"stat"); card.append(node("span",name,"muted"),node("strong",value,"figure")); cards.append(card);
    }
    p.append(cards,node("h2","Monthly cash flow")); months(a);
    p.append(node("p",report.transactions.length + " transactions · " + report.skipped_rows.count + " skipped","muted"));
  } else if (active === "Categories") {
    p.append(node("h2","Spending by category")); plot("bar",a.by_category.map(x=>x.category),
      [{label:"Spending",data:a.by_category.map(x=>x.total),backgroundColor:"#569a75"}]);
    table("",["Category","Spending","Share"],a.by_category.map(x=>[x.category,money(x.total),percent(x.pct_of_spend)]));
    table("Monthly budgets",["Category","Limit","Actual","Remaining"],a.budget_vs_actual.map(x=>[
      x.category,money(x.limit),money(x.actual),node("span",money(x.remaining),x.over?"risk":"")]));
  } else if (active === "Trends") {
    p.append(node("h2","Monthly cash flow")); months(a);
    table("",["Month","Income","Spending"],a.monthly.map(x=>[x.month,money(x.income),money(x.spending)]));
    table("Month-over-month change",["Category","Change"],a.mom_change.map(x=>[x.category,percent(x.change_pct)]));
  } else if (active === "Forecast") {
    table("Spending forecast",["Category","Month end","Next month","Budget risk","Method"],report.forecast.per_category.map(x=>[
      x.category,money(x.projected_month_end),money(x.projected_next_month),x.overspend_risk?node("strong","Over limit","risk"):"—",x.method]));
  } else if (active === "Raw data") {
    table("Transactions",["Date","Merchant","Amount","Category","Source"],report.transactions.map(t=>[
      t.date,t.merchant,money(t.amount),rawSelect(t),t.category_source]));
  } else {
    p.append(node("h2","Budget advice"));
    if (stale) p.append(node("p","Advice is outdated. Regenerate it for the current report.","risk"));
    p.append(button(advice?"Regenerate advice":"Generate advice",()=>task("Generating advice…",async()=>{
      advice=await api("/api/advice",{method:"POST",headers:{...headers(),"Content-Type":"application/json"},
        body:JSON.stringify({analysis:a,forecast:report.forecast})}); stale=false; render();
    })));
    advice?.warnings.forEach(w=>p.append(node("p",w)));
    advice?.insights.forEach(i=>{const card=node("article",null,i.severity);card.append(node("h3",i.title),node("p",i.detail));p.append(card);});
  }
}
el("file").onchange=()=>task("Reading CSV…",()=>selectFile(el("file").files[0]));
el("run").onclick=()=>task("Analyzing statement…",()=>analyze(false));
el("sample").onclick=sample;
el("budgets").onchange=()=>{if(report) task("Updating budgets and forecast…",()=>analyze(true));};
el("reset").onclick=()=>{if(confirm("Clear all saved merchant corrections in this browser?")) task("Resetting corrections…",async()=>{
  corrections=Object.create(null);persist("corrections",corrections);if(report) await analyze(true);
});};
for(const label of sections) el("tabs").append(button(label,()=>{active=label;render();}));
task("Loading configuration…",async()=>{
  corrections=loadMap("corrections"); known=loadMap("known");
  config=await api("/api/config"); el("code-label").hidden=!config.access_required;
  for(const category of config.categories){
    const label=node("label",category), input=node("input");input.type="number";input.min="0";input.step="any";
    input.value=config.budgets[category]??"";input.placeholder="No limit";input.dataset.category=category;
    label.append(input);el("budgets").append(label);
  }
  render();
});
