// The interactive sandbox never sends events or writes to a shared datapack.
// It uses the recorded playbook and exact ordered matches in the public library.
const channelFor={DENIED:"Login",REGION:"Login",DEVICE:"Device",RESET:"Support",PROBE:"Payment",PAYEE:"Payment"};
const exampleSequence=()=>[{code:"DENIED",minute:0},{code:"DEVICE",minute:1}];
let sequence=exampleSequence(), gap=1;

function simulate(steps,shared) {
  const current=steps.at(-1);
  if(!current)return null;
  const counts={}, retained=[];
  for(const s of [...steps].reverse()) {
    if(current.minute-s.minute>rules.window_minutes) break;
    if(!shared && channelFor[s.code]!==channelFor[current.code])continue;
    counts[s.code]=(counts[s.code]||0)+1;
    if(counts[s.code]<=rules.max_per_kind)retained.unshift(s);
  }
  const parts=retained.map(s=>[d.labels[s.code],rules.points[s.code]]);
  if(new Set(retained.map(s=>channelFor[s.code])).size>1)parts.push(["Multiple channels",rules.cross_channel]);
  const match=d.library.find(p=>{
    let i=0;
    for(const s of retained)if(p.sequence[i]===s.code)i++;
    return i===p.sequence.length;
  });
  if(match)parts.push([match.id+" · "+match.title,rules.pattern_match]);
  const score=Math.min(100,parts.reduce((sum,[,pts])=>sum+pts,0));
  return {score,parts,action:score>=rules.block?"Block":score>=rules.step_up?"Step-up":"Allow"};
}
function simResult(shared){
  const t=simulate(sequence,shared), title=shared?"Shared memory":"Isolated agent";
  return `<article class="panel section sim-card">
    <div class="spread"><h2>${title}</h2>${t?badge(t.action):""}</div>
    ${!t?"<p>Add a signal to see the decision.</p>":`
    <div class="big">${t.score}<span>/ 100</span></div>
    <div class="sim-scale" style="--c:${actionColor[t.action]}"><i style="width:${t.score}%"></i></div>
    <div class="spread"><small>Step-up at ${rules.step_up}</small><small>Block at ${rules.block}</small></div>
    <div class="block">${t.parts.map(([name,v])=>part(name,"+"+v)).join("")}</div>`}
  </article>`;
}
function renderSimulation(){
  const controls=`<button class="outline" data-sim="example">${icon("RotateCcw",15)}Load example</button><button class="outline" data-sim="reset" ${sequence.length?"":"disabled"}>Clear all</button>`;
  const recent=sequence.at(-1);
  const delay=[1,5,15,30,31,60];
  $("body").innerHTML=head("Signal simulator","<p>Build a sequence for one synthetic account and compare both decisions.</p>",controls)+`
    <section class="grid sim-layout"><article class="panel section">
      <div class="spread"><h2>Add a signal</h2>
      <select id="gap" aria-label="Minutes since the last signal" ${recent?"":"disabled"}>${delay.map(v=>`<option value="${v}" ${gap===v?"selected":""}>+${v} min</option>`).join("")}</select></div>
      <div class="sim-pad">${Object.entries(channelFor).map(([code,a])=>`<button data-signal="${code}">${token(...agents[a])}<span>${d.labels[code]}<small>${a} · +${rules.points[code]}</small></span></button>`).join("")}</div>
      <p>Each new signal arrives after the selected delay. Choose 31 minutes to let the previous signals expire.</p>
      </article>
      ${simResult(true)}${simResult(false)}
    </section>
    <section class="panel table-panel">
      <div class="panel-title spread"><div class="row"><h2>Signal history</h2><span class="count">${sequence.length}</span></div><button class="link" data-sim="undo" ${recent?"":"disabled"}>${icon("ArrowLeft",15)} Undo last</button></div>
      <div class="scroll"><table><thead><tr><th>Elapsed</th><th>Agent</th><th>Signal</th><th>Shared memory</th><th>Isolated agent</th></tr></thead><tbody>
      ${sequence.map((s,i)=>{
        const steps=sequence.slice(0,i+1);
        const expired=recent.minute-s.minute>rules.window_minutes;
        return `<tr><td>${s.minute} min</td><td>${agent(channelFor[s.code])}</td><td>${d.labels[s.code]}${expired?" <small>· Expired</small>":""}</td>${[true,false].map(flag=>{
          const t=simulate(steps,flag);return `<td><span class="row">${badge(t.action)}${t.score}</span></td>`;
        }).join("")}</tr>`;
      }).reverse().join("")||'<tr><td colspan="5" class="empty">Choose a signal above to start.</td></tr>'}
      </tbody></table></div>
    </section>
    <div class="sim-info"><span>${icon("Info",16)}</span><p>Runs locally using playbook ${rules.id}. The first matching sequence in the six-case library earns the bonus. The recorded benchmark uses Meko hybrid retrieval. Your simulation stays in this tab.</p></div>`;
}
document.addEventListener("change",e=>{if(e.target.id==="gap")gap=Number(e.target.value);});
document.addEventListener("click",e=>{
  const target=e.target.closest("button[data-sim],button[data-signal]");
  if(!target)return;
  const {sim,signal}=target.dataset;
  if(signal)sequence.push({code:signal,minute:sequence.length?sequence.at(-1).minute+gap:0});
  if(sim==="undo")sequence.pop();
  if(sim==="reset"){gap=1;sequence=[];}
  if(sim==="example"){gap=1;sequence=exampleSequence();}
  renderSimulation();
  if(signal)document.querySelector(`[data-signal="${signal}"]`).focus({preventScroll:true});
});
