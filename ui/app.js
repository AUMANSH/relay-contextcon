"use strict";
const $ = id=>document.getElementById(id);
const d = JSON.parse($("payload").textContent), ev = d.events;
const byId=Object.fromEntries(ev.map(e=>[e.id,e])), incidents = {};
d.truth.forEach((c,i)=>c.events.forEach(id=>incidents[id]=i));
const roots = {overview:["LayoutDashboard","Overview"],decisions:["ListTree","Decisions"],attacks:["Play","Attack replay"],memory:["Database","Memory"],simulator:["SlidersHorizontal","Simulator"]};
const agents = {Login:["LogIn","#4665f2"],Device:["MonitorSmartphone","#10b6a0"],Payment:["CreditCard","#9064ec"],Support:["Headphones","#f5aa38"]};
const actionColor = {Allow:"#009b79","Step-up":"#c47c0a",Block:"#dc4152",Early:"#009b79","At takeover":"#c47c0a",Missed:"#dc4152"};
const fmt = n=>n.toLocaleString("en-US");
const escape = v=>String(v).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
const icon=(name,size=17)=>`<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[name]}</svg>`;
const badge = text=>`<span class="badge" style="--c:${actionColor[text]}">${text}</span>`;
const token=(name,color)=>`<span class="token" style="--c:${color}">${icon(name,18)}</span>`;
const agent = name=>`<span class="agent">${token(...agents[name])}${name}</span>`;
const key = (color,line=false)=>`<span class="key ${line?"line-key":""}" style="--c:${color}"></span>`;
const risk = t=>`<span class="risk" style="--c:${actionColor[t.action]}"><strong>${t.score}</strong><span class="meter"><i style="width:${t.score}%"></i></span></span>`;
const options=(values,selected)=>values.map(v=>`<option ${v===selected?"selected":""}>${v}</option>`).join("");
const part=(name,value)=>`<div class="spread part"><span>${name}</span><strong>${value}</strong></div>`;
const time = e=>e.at.slice(11,19);
const start = Date.parse(ev[0].at.slice(0,10)+"T06:00:00Z");
const bucket=(e,n)=>Math.floor((Date.parse(e.at)-start)/(n*60000));
const timeAt=min=>new Date(start+min*60000).toISOString().slice(11,16);
let mode="shared", page="overview", interval=30, caseIndex=0, step=0, timer, chosen;
let agentFilter="All agents", actionFilter="All decisions", kindFilter="All events", query="", offset=0;
const tr=()=>d.traces[mode], met=()=>d.metrics[mode], other=()=>mode==="shared"?"isolated":"shared";
const signals = ev.filter(e=>d.traces.shared[e.id].code);
const acctCount=new Set(ev.map(e=>e.account)).size;
const sub=`<p class="sub">${fmt(ev.length)} events <i class="dot"></i> ${acctCount} accounts <i class="dot"></i> ${d.truth.length} takeover attempts</p>`;
const rules=d.rules;
function modes(){
  return `<div class="segment" aria-label="Detection mode">${["shared","isolated"].map(v=>`<button data-mode="${v}" class="${v===mode?"active":""}" aria-pressed="${v===mode}">${icon(v==="shared"?"Network":"Split",15)}${v==="shared"?"Shared memory":"Isolated"}</button>`).join("")}</div>`;
}
function head(title,summary,buttons=""){
  return `<div class="head spread"><div><h1>${title}</h1>${summary}</div><div class="actions">${buttons}</div></div>`;
}
function series(events,mins=60){
  let a=Array(720/mins).fill(0);
  events.forEach(e=>a[bucket(e,mins)]++);
  return a;
}
function path(points){
  return points.map(([x,y],i)=>{
    if(!i) return `M${x},${y}`;
    const [px,py]=points[i-1],dx=(x-px)*.44;
    return ` C${px+dx},${py} ${x-dx},${y} ${x},${y}`;
  }).join("");
}
function gradient(id,col,opacity){
  return `<defs><linearGradient id="${id}" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stop-color="${col}" stop-opacity="${opacity}"/><stop offset="100%" stop-color="${col}" stop-opacity=".015"/></linearGradient></defs>`;
}
function spark(id,data,color){
  const max=Math.max(...data,1);
  const curve=path(data.map((v,i)=>[i*110/(data.length-1),42-38*v/max]));
  return `<svg class="spark" viewBox="0 0 110 46" preserveAspectRatio="none" aria-hidden="true">${gradient(id,color,.19)}<path d="${curve} V46H0Z" fill="url(#${id})"/><path d="${curve}" stroke="${color}" fill="none" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>`;
}
function stat(name,value,unit,detail,id,color,data){
  return `<div class="stat panel"><div class="kpi-label">${token(id,color)}${name}</div><div class="big">${value}<span>${unit}</span></div><p>${detail}</p>${spark(id,data,color)}</div>`;
}
function stats(){
  const m=met(), early=m.cases.filter(x=>x.outcome==="Early"), fp=ev.filter(e=>incidents[e.id]===undefined && tr()[e.id].action!=="Allow");
  let lead=Array(12).fill(0),count=series(early.map(x=>byId[x.first]));
  early.forEach(c=>lead[bucket(byId[c.first],60)]+=c.steps);
  return `<div class="stats grid">
    ${stat("Caught early",m.early,`/ ${m.attempts}`,`<b style="color:var(--green)">${m.early_pct}%</b> of takeover attempts`,"ShieldCheck","#3b5bec",count)}
    ${stat("Average lead",m.mean_steps?.toFixed(2)??"—","steps","Before account takeover","Timer","#00ac96",lead.map((v,i)=>v/(count[i]||1)))}
    ${stat("False positives",m.false_positives,"",`<b>${m.false_pct.toFixed(2)}%</b> of benign events`,"TriangleAlert","#ec9b22",series(fp))}
    ${stat("Risk signals",signals.length,"",`<b>${(100*signals.length/ev.length).toFixed(1)}%</b> of all events`,"Layers","#8b5ae7",series(signals))}
  </div>`;
}
function charts(){
  const distribution=Object.entries(agents).map(([a,[,color]])=>[a,color,signals.filter(e=>e.agent===a).length]).sort((a,b)=>b[2]-a[2]);
  let sum=0;
  const ring=distribution.map(([a,color,n])=>{
    let pct=n*100/signals.length;
    let v=`<circle cx="90" cy="90" r="76" pathLength="100" stroke="${color}" stroke-width="20" fill="none" stroke-dasharray="${Math.max(0,pct-.7)} ${100-pct+.7}" stroke-dashoffset="-${sum}" transform="rotate(-90 90 90)"><title>${a} · ${n}</title></circle>`;
    sum+=pct;
    return v;
  }).join("");
  return `<section class="grid charts">
  <article class="panel plot"><div class="spread"><h2>Risk activity</h2>
  <select id="period" aria-label="Time interval">${options(["15 min","30 min","60 min"],interval+" min")}</select></div>
  <div class="legend"><span class="label">${key("#4162f3",true)}Risk signals</span><span class="label">${key("#f29c37",true)}Step-ups & blocks</span></div>
  <div class="graph" id="chart"></div></article>
  <article class="panel donut-panel"><div class="spread"><h2>Signals by agent</h2><button data-do="agents" aria-label="About agent signals">${icon("Info",16)}</button></div>
  <div class="donut-row"><div class="donut"><svg viewBox="0 0 180 180" aria-label="Signal distribution">${ring}</svg><div><div class="big">${signals.length}</div><small>Signals</small></div></div>
  <div class="breakdown">${distribution.map(([a,color,n])=>`<button data-agent="${a}" title="Inspect ${a} signals"><span class="label">${key(color)}${a}</span><strong>${n}</strong></button>`).join("")}</div></div>
  <div class="bottom spread"><button class="link" data-do="info">${icon("ChartColumn",15)} Compare runs</button><a class="link" href="#memory">View memory ${icon("ArrowRight",15)}</a></div></article>
  </section>`;
}
function plot(){
  const target=$("chart"); if(!target) return;
  const width=target.clientWidth, height=target.clientHeight, top=10,left=27, bottom=height-28, right=width-18;
  let data=[series(signals,interval),series(ev.filter(e=>tr()[e.id].action!=="Allow"),interval)];
  const max=Math.max(4,Math.ceil(Math.max(...data.flat())/4)*4), n=data[0].length;
  let x=i=>left+(right-left)*i/(n-1),y=v=>bottom-(bottom-top)*v/max;
  let markup="";
  for(let i=0;i<=4;i++){
    let value=max*i/4,py=y(value);
    markup+=`<text x="0" y="${py+4}">${value}</text><line x1="${left}" x2="${right}" y1="${py}" y2="${py}" stroke="#e2e8f2" ${i?'stroke-dasharray="4 4"':""}/>`;
  }
  for(let i=0;i<n;i+=(width<440?180:120)/interval) markup+=`<text text-anchor="middle" x="${x(i)}" y="${height-4}">${timeAt(i*interval)}</text>`;
  data.forEach((values,j)=>{
    const color=["#4162f3","#f29c37"][j],curve=path(values.map((v,i)=>[x(i),y(v)]));
    markup+=gradient("area"+j,color,j?.12:.22)+`<path d="${curve} V${bottom} H${left}Z" fill="url(#area${j})"/><path d="${curve}" stroke="${color}" stroke-linecap="round" stroke-width="${j?2.25:2.7}" fill="none"/>`;
  });
  target.innerHTML=`<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Counts per ${interval} minutes, UTC">${markup}<g id="cursor"></g></svg>`;
  target.onpointermove=e=>{
    const i=Math.max(0,Math.min(n-1,Math.round((e.clientX-target.getBoundingClientRect().x-left)*(n-1)/(right-left))));
    $("cursor").innerHTML=`<path d="M${x(i)},${top}V${bottom}" stroke="#93a2bc" stroke-dasharray="3 3"/>`+data.map((s,j)=>`<circle cx="${x(i)}" cy="${y(s[i])}" r="5" fill="${j?"#f29c37":"#4162f3"}" stroke="white" stroke-width="2"/>`).join("");
    $("tip").innerHTML=`<b>${timeAt(interval*i)} – ${timeAt(interval*(i+1))} UTC</b>${part("Risk signals",data[0][i])}${part("Step-ups & blocks",data[1][i])}`;
    $("tip").style.left=Math.min(innerWidth-205,e.clientX+12)+"px";
    $("tip").style.top=Math.max(8,e.clientY-120)+"px";
    $("tip").hidden=false;
  };
  target.onpointerleave=()=>{$("tip").hidden=true; $("cursor").innerHTML="";};
}
function table(title,full){
  return `<section class="panel table-panel">
  <div class="panel-title spread"><div class="row"><h2>${title}</h2>${full?'<span class="count" id="count"></span>':""}</div>
  ${full?`<div class="filters">
    <label class="search">${icon("Search",16)}<input id="query" type="search" placeholder="Search account, event or signal" aria-label="Search decisions" value="${escape(query)}"></label>
    <select id="agentFilter" aria-label="Agent">${options(["All agents",...Object.keys(agents)],agentFilter)}</select>
    <select id="actionFilter" aria-label="Decision">${options(["All decisions","Allow","Step-up","Block"],actionFilter)}</select>
    <select id="kindFilter" aria-label="Event type">${options(["All events","Risk signals","False positives","Attack steps","Interventions"],kindFilter)}</select>
    <button class="square" data-do="clear" title="Reset filters" aria-label="Reset filters">${icon("RotateCcw",15)}</button>
  </div>`:`<a class="link" href="#decisions" data-do="all">View all decisions ${icon("ArrowRight",15)}</a>`}</div>
  <div class="scroll"><table><thead><tr><th>Time (UTC)</th><th>Account</th><th>Agent</th><th>Observation</th><th>Risk score</th><th>Decision</th><th aria-label="Details"></th></tr></thead><tbody id="rows"></tbody></table></div>
  ${full?'<div id="pages" class="pager spread"></div>':""}</section>`;
}
function renderRows(){
  let full=page==="decisions";
  const rows=ev.filter(e=>{
    let t=tr()[e.id], attack=incidents[e.id]!==undefined;
    if(!full) return t.action!=="Allow";
    if(agentFilter!=="All agents" && e.agent!==agentFilter) return false;
    if(actionFilter!=="All decisions" && t.action!==actionFilter) return false;
    if(kindFilter==="Risk signals" && !t.code || kindFilter==="False positives" && (attack||t.action==="Allow") ||
       kindFilter==="Attack steps" && !attack || kindFilter==="Interventions" && t.action==="Allow") return false;
    return [e.account,e.id,t.finding,t.pattern,e.agent,t.code,t.action,attack?d.truth[incidents[e.id]].id:""].join(" ").toLowerCase().includes(query.trim().toLowerCase());
  }).reverse();
  const size=full?15:6;
  if(offset>=rows.length||!full) offset=0;
  $("rows").innerHTML=rows.slice(offset,offset+size).map(e=>{
    const t=tr()[e.id];
    return `<tr tabindex="0" data-id="${e.id}" aria-label="Open ${e.id} trace"><td class="muted">${time(e)}</td><td><strong>${e.account}</strong></td><td>${agent(e.agent)}</td><td>${escape(t.finding)}</td><td>${risk(t)}</td><td>${badge(t.action)}</td><td>${icon("ChevronRight")}</td></tr>`;
  }).join("")||'<tr><td colspan="7" class="empty">No decisions match these filters. <button class="link" data-do="clear">Clear filters</button></td></tr>';
  if(!full) return;
  $("count").textContent=fmt(rows.length);
  $("pages").innerHTML=`<span class="muted">${rows.length?fmt(offset+1):0}–${fmt(Math.min(offset+size,rows.length))} of ${fmt(rows.length)}</span><div class="row"><button class="square" data-do="prev" aria-label="Previous page" ${!offset?"disabled":""}>${icon("ChevronLeft")}</button><button class="square" data-do="next" aria-label="Next page" ${offset+size>=rows.length?"disabled":""}>${icon("ChevronRight")}</button></div>`;
}

function detailBody(id,compact=false){
  const t=tr()[id], otherTrace=d.traces[other()][id], e=byId[id], item=d.truth[incidents[id]];
  const p=d.library.find(x=>x.id===t.pattern);
  const labels=`<div class="block"><div class="spread"><h3>Risk breakdown</h3><small>Playbook ${t.policy}</small></div>
    ${t.parts.map(s=>part(escape(s.label)+(s.event?` <small>· ${s.event}</small>`:""),"+"+s.points)).join("")||"<p>No current or recent risk signals.</p>"}
    <div class="spread total"><span>Risk score ${t.raw>100?"<small>· capped at 100</small>":""}</span><strong>${t.score} / 100</strong></div>
    <div class="isolated">${mode==="shared"?"Isolated agent":"With shared memory"} &nbsp; <b>${otherTrace.action}</b> · ${otherTrace.score}/100</div>
  </div>`;
  if(compact) return `<div class="spread"><h3>${t.finding}</h3><button data-id="${id}" class="link">Full trace ${icon("ArrowRight",14)}</button></div>${labels}`;
  return `<div class="detail-hero"><div class="spread">${agent(t.agent)}${badge(t.action)}</div>
  <h2>${e.account} · ${t.score}/100</h2><p>${t.reason} ${{Allow:"Continue the request.", "Step-up":"Verify identity using a trusted factor.",Block:"Hold the request for review."}[t.action]}</p>
  <p>${time(e)} UTC · ${item?item.id+" · "+item.name:t.action==="Allow"?"Benign event":"False positive"}</p></div>
  ${labels}
  <div class="block"><h3>Prior signals · ${rules.window_minutes} min</h3>
  ${t.previous.map(prev=>`<button class="ref" data-id="${prev}">${token(...agents[byId[prev].agent])} ${tr()[prev].finding} <small>${time(byId[prev])} ›</small></button>`).join("")||"<p>No eligible prior signals for this account.</p>"}
  <p>${t.saved?`The ${e.agent.toLowerCase()} agent saved this signal in ${mode==="shared"?"shared memory":"its own memory"}.`:"No new signal was written."}</p></div>
  <div class="block"><h3>Historical pattern search</h3>${p?`<b>${p.id} · ${p.title}</b><p>${p.summary} The observed order matches this case.</p>`:`<p>${t.search?"No retrieved case matched the signal order.":"Search starts with two risk signals."}</p>`}
  ${t.search?`<div class="chips">${t.search.hits.map(h=>`<span class="chip ${h.id===t.pattern?"blue":""}">${h.id}${h.id===t.pattern?" ✓":""}</span>`).join("")}</div><small>${t.search.method} · ${escape(t.search.query)}</small>`:""}</div>
  <div class="block"><h3>Policy thresholds</h3>${part("Allow","0 – "+(rules.step_up-1))}${part("Step-up",rules.step_up+" – "+(rules.block-1))}${part("Block",rules.block+" – 100")}</div>
  <details><summary>Trace data & retrieval IDs</summary><pre>${escape(JSON.stringify({event:e,mode,trace:t,policy_ref:d.policy_ref,conversations:d.meko?.conversations},null,2))}</pre></details>
  <div class="block actions"><button class="outline" data-save="trace">${icon("Download")} Save trace</button>${item?`<button class="primary" data-case="${incidents[id]}">Replay attack ${icon("Play",15)}</button>`:""}</div>`;
}
function dialog(title,html){
  clearInterval(timer);timer=null;
  const el=$("detail");
  el.innerHTML=`<div class="drawer-title spread"><h2 id="dialogTitle">${title}</h2><button data-do="close" class="square" aria-label="Close">${icon("X")}</button></div><div class="drawer-body">${html}</div>`;
  el.setAttribute("aria-labelledby","dialogTitle");
  if(!el.open)el.showModal();
  el.scrollTop=0;
}
function trace(id){
  chosen=id;
  dialog("Decision trace · "+id,detailBody(id));
}
function replayPane(){
  const c=d.truth[caseIndex], result=met().cases[caseIndex], ended=step===c.events.length-1;
  const lead=result.outcome==="Early"?result.steps+" step"+(result.steps===1?"":"s")+" early":result.outcome;
  return `<article class="panel">
  <div class="spread replay-head"><div><h2>${c.name}</h2><p>${c.id} · ${c.account} · ${lead}</p></div>
  <div class="row">
    <button class="square" data-do="backstep" aria-label="Previous step" ${!step?"disabled":""}>${icon("ChevronLeft")}</button>
    <button class="primary" data-do="play">${icon(timer?"Pause":ended?"RotateCcw":"Play",16)}${timer?"Pause":ended?"Restart":"Play"}</button>
    <button class="square" data-do="forward" aria-label="Next step" ${ended?"disabled":""}>${icon("ChevronRight")}</button>
  </div></div>
  <div class="timeline">${c.events.map((id,i)=>{
    const e=byId[id],t=tr()[id];
    return `<button data-step="${i}" class="step ${step===i?"focus":step<i?"future":""}"><span class="number">${i+1}</span>${agent(e.agent)}<span>${step<i?"Pending event":t.finding}<br><small>${time(e)}${i===c.events.length-1?" · Takeover boundary":""}</small></span>${step<i?"<span></span><span></span>":risk(t)+badge(t.action)}</button>`;
  }).join("")}</div>
  <div class="evidence">${detailBody(c.events[step],true)}<small>Counterfactual replay continues after an intervention. Select any step to inspect its evidence.</small></div></article>`;
}
function attackPage(){
  return head("Attack replay",`<p>${met().early} early · ${met().late} at takeover · ${met().missed} missed</p>`,modes())+`
  <div class="grid cases"><aside class="panel side"><div class="spread panel-title"><h2>Planted attacks</h2><span class="count">${d.truth.length}</span></div>
  <div class="case-list">${d.truth.map((c,i)=>{
    const r=met().cases[i];
    return `<button class="case-row ${i===caseIndex?"selected":""}" data-case="${i}"><span class="spread">${c.name} ${badge(r.outcome)}</span><small>${c.id} · ${c.account} ${r.steps?"· "+r.steps+" early":""}</small></button>`;
  }).join("")}</div></aside><div id="replay">${replayPane()}</div></div>`;
}
function memoryPage(){
  return head("Memory",`<p>${d.backend} · Shared run · ${signals.length} risk signals · ${d.library.length} confirmed patterns</p>`,
    `<button class="outline" data-do="rules">${icon("BookOpen")} Playbook ${rules.id}</button>`)+`
  <div class="panel section strip spread"><div class="row">${token("Activity","#3b5bec")}<div><h2>Risk signals</h2><p>${fmt(ev.length-signals.length)} routine observations excluded from memory. Each agent can recall ${rules.window_minutes} minutes of account history.</p></div></div><button class="link" data-do="signals">Review signals ${icon("ArrowRight",15)}</button></div>
  <div class="panel section strip"><div class="row">${token("Fingerprint","#8c57dc")}<div><h2>Confirmed patterns</h2><p>${d.metrics.shared.pattern_uses} decisions used a verified pattern. Only an ordered match earns the ${rules.pattern_match}-point bonus.</p></div></div></div>
  <section class="grid library">${d.library.map(p=>{
    const uses=Object.values(d.traces.shared).filter(t=>t.pattern===p.id);
    return `<article class="panel section"><div class="spread"><span class="chip blue">${p.id}</span><small>Confirmed ${p.confirmed}</small></div><h2>${p.title}</h2><p>${p.summary}</p>
      <div class="chips">${p.sequence.map(s=>`<span class="chip">${d.labels[s]}</span>`).join(icon("ArrowRight",13))}</div>
      <button class="link" data-pattern="${p.id}" ${uses.length?"":"disabled"}>${uses.length} matching decisions ${icon("ArrowRight",15)}</button></article>`;
  }).join("")}</section>`;
}
function rulesText(){
  return `<div class="block"><h3>${rules.id} · Risk points</h3>${Object.entries(rules.points).map(([k,v])=>part(d.labels[k],v)).join("")}
    ${part("Multiple channels",rules.cross_channel)}${part("Confirmed pattern",rules.pattern_match)}</div>
    <div class="block"><h3>Evaluation</h3><p>Count at most ${rules.max_per_kind} observations of each kind in ${rules.window_minutes} minutes. Add one bonus for multiple channels and one for the highest-ranked confirmed sequence that matches in order. Cap the result at 100.</p>
    <p>Step up at ${rules.step_up} points. Block at ${rules.block} points. Allow lower scores.</p></div>`;
}
function runInfo(){
  return `<div class="callout"><h3>${d.backend} · Seed ${d.seed}</h3>${sub}<p>${ev[0].at.slice(0,10)} · 06:00 – 18:00 UTC</p></div>
  <div class="block"><h3>Detection comparison</h3>
  <p>Sharing signals changed early detection from <b>${d.metrics.isolated.early_pct}%</b> to <b>${d.metrics.shared.early_pct}%</b>. False positives changed from <b>${d.metrics.isolated.false_positives}</b> to <b>${d.metrics.shared.false_positives}</b>.</p>
  <div class="scroll"><table><thead><tr><th>Mode</th><th>Early</th><th>Avg. lead</th><th>False alerts</th></tr></thead><tbody>
  ${Object.entries(d.metrics).map(([k,m])=>`<tr><td>${{shared:"Shared",isolated:"Isolated",no_patterns:"No patterns"}[k]}</td><td>${m.early}/${m.attempts}</td><td>${m.mean_steps??"—"}</td><td>${m.false_positives}</td></tr>`).join("")}</tbody></table></div></div>
  <div class="block"><h3>How to read these numbers</h3><p>Early means a step-up or block before the final attack event. Lead counts the remaining attack steps, averaged over early detections only.</p><p>A false positive is any intervention on a benign event. Of ${met().benign} benign events, ${met().false_blocks} were blocked in the ${mode} run.</p>
  <p>Isolated agents retain their own signals and the same incident library. The third run shares signals without matching historical cases. All scores are simulated.</p></div>
  ${d.meko?`<div class="block"><h3>Meko run · ${d.meko.run}</h3>${Object.entries(d.meko.packs).map(([k,v])=>`<p>${k} datapack<br><span class="mono">${v}</span></p>`).join("")}<p>Audit artifact<br><span class="mono">${d.meko.artifact||"See run log"}</span></p></div>`:'<p>This snapshot used local memory. No Meko API calls were made.</p>'}`;
}
function exportMenu(){
  dialog("Export run",[
    ["report","FileJson","Full audit report","Events, labels, traces and comparisons · JSON"],
    ["cases","ListChecks","Attack results","Detection and lead per incident · CSV"],
    ["events","Activity","Event stream","Observations without labels · JSONL"],
    ["log","ListTree","Decision log",`All ${mode} decisions · JSONL`]
  ].map(([v,i,title,desc])=>`<button class="download" data-save="${v}">${token(i,"#3b5bec")}<span>${title}<small>${desc}</small></span>${icon("Download")}</button>`).join(""));
}
function download(v){
  let text,ext="json";
  if(v==="trace") text=JSON.stringify({event:byId[chosen],mode,trace:tr()[chosen],rules,policy_ref:d.policy_ref},null,2);
  if(v==="report")text=JSON.stringify(d);
  if(v==="cases"){
    ext="csv";
    text=["case,account,scenario,mode,boundary,outcome,first_alert,steps_early",...Object.entries(d.metrics).flatMap(([k,m])=>m.cases.map((r,i)=>{
      const c=d.truth[i];return [c.id,c.account,c.name,k,c.events.at(-1),r.outcome,r.first,r.steps].join(",");
    }))].join("\r\n");
  }
  if(v==="events"||v==="log"){ext="jsonl";text=(v==="events"?ev:Object.values(tr())).map(x=>JSON.stringify(x)).join("\n");}
  const url=URL.createObjectURL(new Blob([text],{type:"application/octet-stream"})),a=document.createElement("a");
  a.href=url;a.download="relay-"+(v==="trace"?chosen:v)+"."+ext;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
}

function stop(){
  clearInterval(timer);timer=null;
}
function reset(){
  agentFilter="All agents";actionFilter="All decisions";kindFilter="All events";query="";offset=0;
}
function navigate(to){
  if(page===to)render();
  else location.hash=to;
}
function render(){
  stop();$("tip").hidden=true;
  page=Object.hasOwn(roots,location.hash.slice(1))?location.hash.slice(1):"overview";
  $("nav").innerHTML=Object.entries(roots).map(([k,[i,t]])=>`<a href="#${k}" class="${k===page?"active":""}" ${k===page?'aria-current="page"':""}>${icon(i)}${t}</a>`).join("");
  if(page==="overview"){
    const watch = d.meko?.redacted ? `<button class="outline" data-do="watch">${icon("CirclePlay",16)}Watch demo</button>` : "";
    $("body").innerHTML=head("Detection overview",sub,modes()+watch+`<button class="primary" data-do="replay">${icon("Play",15)}Replay attacks</button>`)+stats()+charts()+table("Recent interventions",false);
    renderRows();plot();
  }
  if(page==="decisions"){
    $("body").innerHTML=head("Decision log",`<p>${["Allow","Step-up","Block"].map((v,i)=>fmt(met().actions[v]||0)+" "+["allowed","step-ups","blocked"][i]).join(" · ")}</p>`,modes())+table("All decisions",true);
    renderRows();
  }
  if(page==="attacks"){
    $("body").innerHTML=attackPage();
    const list=document.querySelector(".case-list"), item=list.querySelector(".selected");
    list.scrollTop=Math.max(0,item.offsetTop-list.firstElementChild.offsetTop-list.clientHeight/2+item.clientHeight/2);
  }
  if(page==="memory")$("body").innerHTML=memoryPage();
  if(page==="simulator")renderSimulation();
}
function gotoStep(index){
  stop();step=Math.max(0,Math.min(d.truth[caseIndex].events.length-1,index));$("replay").innerHTML=replayPane();
}
function play(){
  if(timer){gotoStep(step);return;}
  if(step===d.truth[caseIndex].events.length-1)step=0;
  timer=setInterval(()=>{
    if(++step===d.truth[caseIndex].events.length-1)stop();
    $("replay").innerHTML=replayPane();
  },2100);
  $("replay").innerHTML=replayPane();
}
document.addEventListener("click",event=>{
  const el=event.target.closest("button,a,tr[data-id]");
  if(!el)return;
  const x=el.dataset;
  if(x.mode){mode=x.mode;offset=0;render();}
  if(x.id)trace(x.id);
  if(x.agent||x.pattern||x.do==="signals"){
    reset();if(x.agent)agentFilter=x.agent;
    if(x.pattern){query=x.pattern;mode="shared";}
    else kindFilter="Risk signals";
    navigate("decisions");
  }
  if(x.case!==undefined||x.do==="replay"){
    $("detail").close();caseIndex=Number(x.case||0);step=0;navigate("attacks");
  }
  if(x.step!==undefined)gotoStep(+x.step);
  if(x.save)download(x.save);
  switch(x.do){
    case "watch":
      $("videoDialog").showModal();
      if(!$("player").src)$("player").src=location.protocol==="file:"?"../Relay-demo.mp4":"./Relay-demo.mp4";
      $("player").play().catch(()=>{});
      break;
    case "stopVideo":$("videoDialog").close();break;
    case "all":reset();break;
    case "clear":reset();render();break;
    case "info":dialog("Run details",runInfo());break;
    case "export":exportMenu();break;
    case "close":$("detail").close();break;
    case "rules":dialog("Risk playbook",rulesText());break;
    case "agents":dialog("Detection agents",`<p>Each risk event is counted once under its originating agent. Routine observations are excluded.</p>`+Object.entries({Login:"Three or more failed logins or an unusual location.",Device:"A previously unrecognized device.",Payment:"A new payee receiving less than $3 or at least $1,000.",Support:"A password reset without identity verification."}).map(([a,v])=>`<div class="block">${agent(a)}<p style="margin-top:10px">${v}</p></div>`).join(""));break;
    case "prev":offset=Math.max(0,offset-15);renderRows();break;
    case "next":offset+=15;renderRows();break;
    case "backstep":gotoStep(step-1);break;
    case "forward":gotoStep(step+1);break;
    case "play":play();break;
  }
});
$("detail").addEventListener("click",e=>{if(e.target===$("detail")&&e.clientX<$("detail").getBoundingClientRect().left)$("detail").close();});
$("detail").addEventListener("close",()=>{if(page==="attacks"&&$("replay"))$("replay").innerHTML=replayPane();});
$("videoDialog").addEventListener("close",()=>$("player").pause());
$("videoDialog").addEventListener("click",e=>{
  const r=$("videoDialog").getBoundingClientRect();
  if(e.target===$("videoDialog")&&(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom))$("videoDialog").close();
});
document.addEventListener("keydown",e=>{if(e.key==="Enter"&&e.target.matches("tr[data-id]"))trace(e.target.dataset.id);});
document.addEventListener("input",e=>{if(e.target.id==="query"){query=e.target.value;offset=0;renderRows();}});
document.addEventListener("change",e=>{
  let v=e.target.value;
  switch(e.target.id){
    case "period":interval=parseInt(v);plot();return;
    case "agentFilter":agentFilter=v;break;
    case "actionFilter":actionFilter=v;break;
    case "kindFilter":kindFilter=v;break;
    default:return;
  }
  offset=0;renderRows();
});
window.addEventListener("hashchange",()=>{$("detail").close();$("videoDialog").close();render();window.scrollTo(0,0);});
window.addEventListener("resize",plot);
$("source").innerHTML=(d.meko?"Meko snapshot":"Offline replay")+icon("ChevronDown",14);
if(!d.meko)$("source").classList.add("offline");
$("export").innerHTML=icon("Download",16)+"Export";
/*SIMULATOR*/
render();
