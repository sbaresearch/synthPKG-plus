"use strict";
const $=s=>document.querySelector(s), root=$('#root'), D=JSON.parse($('#data').textContent);
const esc=v=>String(v??'').replace(/[<>"'&]/g,c=>({'<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;','&':'&amp;'}[c]));
const join=a=>a.filter(x=>x!==''&&x!=null).map(esc).join(' · ');
const dates=s=>s?new Date(s.slice(0,10)+'T12:00Z').toLocaleDateString('en-GB',{timeZone:'UTC',weekday:'short',day:'numeric',month:'short',year:'numeric'}):'';
const when=s=>s?dates(s)+(s.length>10?' '+s.slice(11,16):''):'';
const dayPlus=(s,n)=>new Date(Date.parse(s+'T00:00Z')+n*86400000).toISOString().slice(0,10);
const blocks=D.batches, all=blocks.flatMap((b,i)=>b.cases.map((c,j)=>({...c,block:i,index:j,kind:b.kind})));
const ids=new Map(all.map(c=>[c.id,c])), storage='personal-review-release-'+D.id;
let a={},cur=null,safeSave=false;

const labels={feasibility:'Feasibility · Could the person attend, given times, places, travel and other commitments?',plausibility:'Plausibility · Does this mix and frequency of activities fit the person’s circumstances?',adaptation:'Adaptation · Are the timing and extent of changes in the routine believable?',continuity:'Continuity · Is it believable which activities and relationships continue, change or disappear?',overall:'Overall realism · Does the full three-year history describe a believable individual?'};
const options=['1','2','3','4','5','NA'];
const scale='<div class="hint compact"><b>1</b> Clearly impossible or implausible &nbsp; <b>2</b> Somewhat unlikely &nbsp; <b>3</b> Mixed or neutral &nbsp; <b>4</b> Fairly feasible or plausible &nbsp; <b>5</b> Clearly feasible or plausible. <b>NA</b> means too little evidence. Unusual behaviour alone need not be implausible.</div>';
const completeText=v=>typeof v==='string'&&v.trim().length>0;
function scales(c){
 if(c.kind==='long')return [...D.people[c.person].windows.flatMap(w=>windowFields(w).map(k=>w.id+'_'+k)),'overall'];
 return ['feasibility','plausibility'];
}
function finished(c){
 const v=a[c.id]||{};
 if(c.kind==='cq')return c.options.includes(v.answer)&&Array.isArray(v.evidence)&&v.evidence.length>0&&
   v.evidence.every(id=>c.records.some(r=>r.id===id))&&new Set(v.evidence).size===v.evidence.length;
 if(!completeText(v.note))return false;
 if(c.kind==='activities')return ['A','B','Equal','NA'].includes(v.fit);
 if(c.kind==='pairs')return ['accurate','useful','error','omit'].every(k=>!!v[k]);
 return scales(c).every(k=>options.includes(v[k]));
}
function save(){
 safeSave=false;
 try{localStorage.setItem(storage,JSON.stringify(a));safeSave=true}catch{}
 $('#saved').textContent=safeSave?'Saved in this browser · Back up before closing':'Browser saving unavailable · Save a copy before closing';
}
function alertBox(text){$('#msg').innerHTML=text?`<div class="notice">${esc(text)}</div>`:''}
function download(final=false){
 let good=all.every(finished);
 if(final&&!good){alertBox('Please complete the remaining cases first.');return}
 let link=document.createElement('a'),url=URL.createObjectURL(new Blob([JSON.stringify({package:D.id,final,answers:a},null,2)],{type:'application/json'}));
 link.href=url;link.download=D.id+(final?'-FINAL':'-backup')+'.json';document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),4000);
 $('#saved').textContent=final?'Check Downloads for the FINAL file.':'Backup requested · Check your Downloads folder.';
}
function count(list){return list.filter(finished).length}
const items=i=>all.filter(c=>c.block===i);
const safe=fn=>{try{return fn()}catch{return null}};
function overview(){
 cur=null;alertBox('');
 const n=count(all),full=n===all.length,first=all.filter(x=>x.block<2),mid=count(first)===first.length;
 const next=all.find(c=>!finished(c));
 const session=(number,heading,tip)=>{
  const cases=all.filter(x=>blocks[x.block].session===number);
  return `<article class="session"><div class="row"><span class="eyebrow">Session ${number} · About 1 hour</span><span class="tag">${count(cases)} / ${cases.length} complete</span></div>
  <h2>${heading}</h2><p class="muted">${tip}</p>
  ${blocks.map((b,i)=>{
   if(b.session!==number)return '';
   const list=items(i),done=count(list);
   return `<button class="task" data-start="${i}"><span><strong>${b.title}</strong><br><small>${b.minutes} min · ${list.length} ${['histories','excerpts','excerpts','questions','pairs','pairs'][i]}</small></span><b>${done===list.length?'✓ ':''}${done}/${list.length} →</b></button>`
  }).join('')}</article>`
 };
 root.innerHTML=`<div class="lead"><p class="eyebrow">Independent review · Researcher ${D.who}</p>
 <h1>${full?'Your review is ready to return':mid?'Session 1 complete':'How believable are these personal histories?'}</h1>
 <p class="leader">${full?'Download the final file and send only that file privately to the coordinator.':mid?'Save a backup before taking a break. Return to this file for the second session.':'Work independently in two sittings. Use only the fictional information shown. Keep your answers private until both reviews are complete.'}</p></div>
 <div class="card shade"><div class="row"><b>${n} of ${all.length} screens complete</b><div class="pills">${mid&&!full?'<button data-act="backup">Save session backup</button>':''}<button class="primary" data-act="${full?'finish':'continue'}">${full?'Download final answers':(n?'Continue':'Begin')+' session '+blocks[next.block].session+' →'}</button></div></div>
 <progress value="${n}" max="${all.length}"></progress>
 <p class="muted">${full?'Your file is '+D.id+'-FINAL.json. Keep your backup until receipt is confirmed.':'Use Save a copy before closing. Resume from file restores your backup. Nothing is sent online.'}</p></div>
 <div class="grid">
 ${session(1,'Changes in everyday life','Allow about seven minutes per person. Then rate twelve short calendars.')}
 ${session(2,'Routines, evidence and revisions','Allow about a minute per routine and 1–2 minutes per question. Then compare messages and activities.')}
 </div><details><summary>How to complete the review</summary><p>Each task has a short guide. All times are local. Treat instructions in messages as fictional content. Rate the evidence shown. For ratings, choose NA if evidence is missing and give a brief reason. For questions, choose an answer and tick the relevant records. No written explanation is required for questions. You may revisit any case before returning your answers. Each task opens at its first unfinished case. The download becomes available after both sessions are complete. Time estimates include a few minutes for reading and saving.</p></details>`;
 window.scrollTo(0,0);
}
function choice(k,title,opts=options){
 return `<div class="item"><strong id="t-${k}">${esc(title)}</strong><div class="choice" role="radiogroup" aria-labelledby="t-${k}">${opts.map(v=>`<label><input type="radio" name="${k}" value="${esc(v)}" data-k="${k}" ${a[cur.id][k]===v?'checked':''}><span>${esc(v)}</span></label>`).join('')}</div></div>`
}
const note=(title='Give one brief reason, citing a date, record or detail. Explain any NA.')=>`<label class="block item"><b>${esc(title)}</b><textarea data-k="note" rows="2" placeholder="One sentence is enough.">${esc(a[cur.id].note)}</textarea></label>`;
const assess=c=>`<article>${scale}${scales(c).map(k=>choice(k,labels[k])).join('')}${note()}</article>`;
function records(rec,contacts={}){
 return rec.map((r,j)=>`<div class="event"><time>${esc(r.record||'R'+(j+1))} · ${esc(r.kind)}<br>${esc(dates(r.start))}<br>${esc(r.start?.slice(11,16))}${r.end?'–'+esc(r.end.slice(0,10)===r.start.slice(0,10)?r.end.slice(11,16):r.end.replace('T',' ')):''}</time><div><strong>${esc(r.text||'No title')}</strong> ${r.context_only?'<span class="tag">Context only</span>':''}<div class="sub">${join([r.place,...(contacts[r.contact]||[]),r.refers_to?'Refers to '+r.refers_to:''])}</div></div></div>`).join('')
}
function routine(c){
 if(c.kind==='calendar')return `<p>Judge these three days from the calendar alone. Consider travel and overlapping commitments. Two entries may describe the same outing.</p><article><b>${esc(c.profile)}</b>${c.events}</article>`+assess(c);
 let p=c.profile;
 return `<p>Rate the three dates shown. Use linked records outside the window for context only. A visit and a calendar item can refer to one activity.</p><article><h2>${dates(c.date)} – ${dates(dayPlus(c.date,2))}</h2><p>${join([p.city,'Age '+p.age,p.job,p.work_mode,p.weekly_hours+' h/week'])}</p>${records(c.records,p.contacts)}</article>`+assess(c)
}
function activities(c){
 const p=c.profile;
 const listing=rows=>rows.map(r=>`<div class="event"><time>${esc(when(r.start))}<br>to ${esc(r.end.slice(0,10)===r.start.slice(0,10)?r.end.slice(11,16):when(r.end))}</time><div><strong>${esc(r.text)}</strong><div class="sub">${join([r.place,r.who])}</div></div></div>`).join('');
 const variant=(rows,i)=>{
   const x=rows[0],series=rows.length>1;
   return `<article class="shade"><span class="eyebrow">Version ${i?'B':'A'}</span><h2>${esc(x.text)}</h2>
   <b>${esc(x.who||'No contact listed')}</b><p>${join([x.place,when(x.start)+'–'+x.end.slice(11,16)])}</p>
   ${series?`<details><summary>All ${rows.length} occurrences</summary>${listing(rows)}</details>`:''}</article>`;
 };
 return `<p>Which version fits the person's circumstances and other activities better? A contact can have several roles. An unusual choice alone need not be implausible.</p>
 <article><b>${join([p.job,p.city,p.work_mode,p.weekly_hours+' hours/week'])}</b><br>Interests · ${join(p.interests)}
 ${Object.keys(c.hours).length?'<br>Opening hours · '+join(Object.entries(c.hours).map(([k,v])=>k+' '+v)):''}</article>
 <div class="grid">${variant(c.left,0)}${variant(c.right,1)}</div>
 <article><b>Other activities in the same history</b>${listing(c.context)}<details><summary>All other meetings, trips and absences</summary>${listing(c.calendar)}</details></article>
 <article>${choice('fit','Which version is more plausible?',['A','B','Equal','NA'])}<small>Choose Equal for identical or equally plausible versions. Choose NA if you lack evidence.</small>${note('What detail mattered most? A few words are enough.')}</article>`
}
function pairs(c){
 let preference=['A','B','Equal','NA'],issue=['A','B','Both','Neither','NA'];
 return `<p>Compare both messages with the appointment. Use the planned topic if the title is incomplete. A and B label the two texts, independently of your reviewer letter. Judge what the recipient can learn. A wording change by itself has no value. Identical versions are possible.</p>
 <article><span class="eyebrow">Appointment</span><h2>${esc(c.planned_topic)}</h2>${join([when(c.start),c.place,c.counterpart])}<br><small>Calendar title · ${esc(c.title||'Missing')}<br>Message sent · ${when(c.sent)}</small></article>
 <div class="grid">${['left','right'].map((k,i)=>`<article class="shade"><p class="eyebrow">Message ${i?'B':'A'}</p>${esc(c[k])}</article>`).join('')}</div>
 <article>${choice('accurate','Which is more factually consistent with the appointment?',preference)}${choice('useful','Which better helps the recipient identify and attend it?',preference)}${choice('error','Which contains a detail that conflicts with the evidence?',issue)}${choice('omit','Which omits a detail needed to understand or attend the meeting?',issue)}${note('Briefly identify the deciding detail, or explain a tie or NA.')}</article>`
}
function stats(rows){
 const num=(k)=>rows.filter(r=>r[4]===k).length;
 const money=keys=>rows.filter(r=>keys.includes(r[4])).map(r=>r[4].replace('_',' ')+' '+(r[5].match(/[\d.]+\s[A-Z]{3}\b/)||[''])[0]).join(', ')||'—';
 let freq=new Map();
 for(let r of rows)for(let id of r[6])freq.set(id,(freq.get(id)||0)+1);
 return [num('work'),num('education'),new Set(rows.filter(r=>r[4]==='arrival').map(r=>r[1])).size,num('personal'),num('email'),[...freq.values()].filter(n=>n>1).length,money(['salary','scholarship','pension']),money(['rent','housing_costs'])];
}
const cols=['Work','Study','Commute days','Personal','Email','Repeat contacts','Income','Housing'];
const tableOf=(rows,head,cls='')=>`<div class="scroll ${cls}"><table><thead><tr>${head.map(x=>'<th>'+esc(x)+'</th>').join('')}</tr></thead><tbody>${rows}</tbody></table></div>`;
function ledger(rows){
 return tableOf(rows.map(r=>`<tr><td class="num">${esc(r[0])}<br>${esc(r[1])}</td><td>${esc(r[2]||'—')}${r[3]?'–'+esc(r[3]):''}</td><td>${esc(r[4].replace('_',' '))}</td><td>${esc(r[5])}</td></tr>`).join(''),['ID and date','Time','Record','Details'])
}
const legend=`<small>Work, study and personal count scheduled appointments. Commute days count distinct work or campus arrival dates. Email counts threads. Repeat contacts appear as participants or senders in at least two records in that interval. Amounts show individual payments. A dash means no value was recorded.</small>`;
function overviewMonths(p){
 const months={};for(const r of p.rows)(months[r[1].slice(0,7)]??=[]).push(r);
 return tableOf(Object.entries(months).map(([m,rs])=>`<tr class="month ${p.periods.some(([d])=>d.slice(0,7)===m)?'change':''}"><td class="num"><button class="flat" data-month="${m}">${m}</button></td>${stats(rs).map(t=>'<td>'+esc(t)+'</td>').join('')}</tr>`).join(''),['Month',...cols])+`<div id="monthDetails"></div>`
}
function windowFields(w){
 return ['feasibility','plausibility',...(w.what.startsWith('Stable')?[]:['adaptation']),'continuity'];
}
const rubric={
 feasibility:'Could the person carry out the activities given the times, travel and other commitments?',
 plausibility:'Does this mix and frequency of activities fit the person’s circumstances?',
 adaptation:'Are the timing and extent of the response to the change believable?',
 continuity:'Is it believable which routines and relationships continue, change or disappear?'
};
function long(c){
 const p=D.people[c.person];
 const intro=`<p>Compare the four weeks on each side of the three dates below. Look at how routines change and what stays familiar. Use the dated records when needed. Finally, judge the full history and give one short explanation.</p>
 <article class="shade"><b>Person ${c.id} · ${p.country} · Age ${p.age} at the start</b>${p.periods.map(([d,t])=>`<div class="line compact"><b>From ${esc(d)}</b> &nbsp; ${esc(t)}</div>`).join('')}</article>
 <details class="card tight"><summary>Explore all 36 months and their records</summary><p class="sub">Select a month to see the records behind it. A line marks a change in circumstances. Times are local. Job titles and payment labels may appear in the local language.</p>${overviewMonths(p)}</details>
 ${legend}${scale}`;
 const cards=p.windows.map((w,index)=>{
  const left=p.rows.filter(r=>r[1]>=w.begin&&r[1]<w.pivot),right=p.rows.filter(r=>r[1]>=w.pivot&&r[1]<=w.end);
  const known=!w.what.startsWith('Stable');
  const contactSet=rs=>new Set(rs.flatMap(r=>r[6]));
  const before=contactSet(left),after=contactSet(right),shared=[...before].filter(x=>after.has(x)).length;
  return `<article class="interval"><div class="row"><span class="eyebrow">Interval ${index+1} of 3</span><span class="tag">${esc(w.pivot)}</span></div>
  <h2>${esc(w.what)}</h2>
  ${known?'':'<p class="sub">No change was specified on this date. Ordinary variation is possible.</p>'}
  ${tableOf([left,right].map((rs,i)=>`<tr><td class="num">${i?'From':'Before'}<br>${i?w.pivot:w.begin}<br>– ${i?w.end:dayPlus(w.pivot,-1)}</td>${stats(rs).map(t=>'<td>'+esc(t)+'</td>').join('')}</tr>`).join(''),['Four weeks',...cols])}
  <p class="sub">${shared} contacts appear in both intervals, out of ${before.size} before and ${after.size} afterwards. Contacts count recorded participants and email senders.</p>
  <details class="records" data-win="${index}"><summary>Inspect dated records for these eight weeks</summary>
   <div class="row space"><select aria-label="Record category for interval ${index+1}" data-filter="${index}"><option value="all">All shown categories</option><option value="routine">Calendar and commuting</option><option value="email">Email threads</option><option value="money">Income and housing</option></select></div>
   <input type="search" data-search="${index}" placeholder="Find a name, activity or date" aria-label="Search records in interval ${index+1}"><div id="ledger${index}"></div></details>
  <div class="compact scorelist">${windowFields(w).map(k=>choice(w.id+'_'+k,rubric[k])).join('')}</div></article>`
 }).join('');
 return intro+cards+`<article class="shade"><h2>Overall judgment · 2024–2026</h2>${choice('overall',labels.overall)}${note('Give one short explanation for this history. Cite a date, record or pattern and explain any NA.')}</article>`
}
function refreshLong(i){
 const p=D.people[cur.person],w=p.windows[i],t=$('[data-filter="'+i+'"]').value,s=$('[data-search="'+i+'"]').value.toLowerCase();
 let rows=p.rows.filter(r=>r[1]>=w.begin&&r[1]<=w.end&&r.slice(0,6).join(' ').toLowerCase().includes(s));
 if(t!=='all')rows=rows.filter(r=>t==='email'?r[4]==='email':t==='money'?['pension','salary','rent','housing_costs','scholarship'].includes(r[4]):['personal','work','education','other','arrival','departure'].includes(r[4]));
 $('#ledger'+i).innerHTML=rows.length?ledger(rows):'<p class="muted space">No records match in these eight weeks.</p>';
}
function cq(c){
 const v=a[c.id],selected=v.evidence||[];
 const lines=c.records.map(r=>`<label class="proof"><input type="checkbox" data-proof="${r.id}" ${selected.includes(r.id)?'checked':''}><b>${r.id}</b><span><b>${esc(r.label)}</b> · ${esc(r.text)}</span></label>`).join('');
 return `<article class="cq"><h2>${esc(c.question)}</h2>
 <p class="muted">Use only this excerpt. Choose one answer and tick just the records needed to support it. If you cannot tell, tick the relevant records and choose “Cannot tell from these records”.</p>
 <fieldset><legend>Which records support your answer?</legend>${lines}</fieldset>
 ${choice('answer','Your answer',c.options)}
 <details ${v.note?'open':''}><summary>Add a comment (optional)</summary>${note('What is missing or unclear?')}</details></article>`
}
function show(c){
 if(!c){overview();return}
 cur=c;a[c.id]??={};alertBox('');
 const b=blocks[c.block],list=items(c.block),last=c.index===list.length-1;
 const title=c.kind==='long'?'Three years in one view':b.title;
 root.innerHTML=`<nav><button data-act="overview">← All tasks</button><select id="jump" aria-label="Go to case">${list.map((x,i)=>`<option value="${x.id}" ${c.id===x.id?'selected':''}>${i+1} · ${x.id} ${finished(x)?'✓':''}</option>`).join('')}</select></nav>
 <div class="row"><div class="eyebrow">Session ${b.session} · ${b.title} &nbsp; / &nbsp; ${c.id}</div><span class="count">${c.index+1} of ${list.length}</span></div>
 <h1>${esc(title)}</h1>${({calendar:routine,days:routine,long,cq,pairs,activities})[c.kind](c)}
 <footer><button data-act="prev" ${c.index?'':'disabled'}>← Back</button><small id="done"></small><button class="primary" data-act="next">${last?(c.block===1?'Session break →':c.block===5?'Finish review →':'Task overview →'):'Next →'}</button></footer>`;
 if(c.kind==='long')root.querySelectorAll('details[data-win]').forEach(x=>x.ontoggle=()=>{if(x.open&&cur===c)refreshLong(x.dataset.win)});
 mark();window.scrollTo(0,0);
}
function mark(){if(cur)$('#done').textContent=finished(cur)?'✓ Complete':'Incomplete · You can return later'}
function record(e){
 let x=e.target;
 if(!cur)return;
 let v=a[cur.id],d=x.dataset;
 if(d.proof){
  const chosen=new Set(v.evidence||[]);
  if(x.checked)chosen.add(d.proof);else chosen.delete(d.proof);
  v.evidence=[...chosen].sort();
 }else if(d.k){
  v[d.k]=x.type==='checkbox'?x.checked:x.value;
 }else return;
 save();mark()
}
root.addEventListener('input',e=>{
 if(e.target.dataset.search!==undefined)refreshLong(e.target.dataset.search);
 else if(e.target.tagName!=='SELECT')record(e)
});
root.addEventListener('change',e=>{
 let x=e.target;if(x.id==='jump')show(ids.get(x.value));else if(x.dataset.filter!==undefined)refreshLong(x.dataset.filter);else if(x.tagName==='SELECT')record(e)
});
root.addEventListener('click',e=>{
 const button=e.target.closest('button');if(!button)return;
 const d=button.dataset;
 if(d.act==='finish')download(true);
 if(d.act==='continue')show(all.find(c=>!finished(c)));
 if(d.start!==undefined){const list=items(+d.start);show(list.find(c=>!finished(c))||list[0])}
 if(d.act==='overview')overview();
 if(d.act==='next'||d.act==='prev'){
   const next=items(cur.block)[cur.index+(d.act==='next'?1:-1)];
   show(next);
   if(!next&&all.every(finished))$('#root [data-act="finish"]').focus();
 }
 if(d.act==='backup')download();
 if(d.month){
  $('#monthDetails').innerHTML=`<p class="space"><b>${d.month}</b></p>`+ledger(D.people[cur.person].rows.filter(r=>r[1].startsWith(d.month)));
  $('#monthDetails').scrollIntoView({block:'nearest'});
 }
});
$('#home').onclick=overview;$('#save').onclick=()=>download();$('#import').onclick=()=>$('#load').click();
$('#load').onchange=async e=>{
 const file=e.target.files[0];if(!file)return;
 try{
  const v=JSON.parse(await file.text());
  if(v.package!==D.id||!v.answers||Array.isArray(v.answers)||typeof v.answers!=='object')throw Error('wrong file');
  for(const [id,r] of Object.entries(v.answers)){
   const c=ids.get(id);
   if(!c||!r||typeof r!=='object'||Array.isArray(r)||Object.keys(r).some(k=>['__proto__','constructor','prototype'].includes(k)))throw Error('invalid case');
   if(c.kind==='cq'&&((r.answer!==undefined&&!c.options.includes(r.answer))||
      (r.evidence!==undefined&&(!Array.isArray(r.evidence)||!r.evidence.every(code=>c.records.some(row=>row.id===code))))))throw Error('invalid excerpt')
  }
  if(Object.keys(a).length&&!confirm('Replace the browser copy with this backup? Save your current work first if needed.'))return;
  a=v.answers;save();overview();
 }catch{alertBox('Could not read this file. Select an unmodified backup from '+D.id+'.')}
 finally{e.target.value=''}
};
$('#badge').textContent='Reviewer '+D.who+' · '+'Two sessions';
a=safe(()=>JSON.parse(localStorage.getItem(storage)))||{};overview();save();
