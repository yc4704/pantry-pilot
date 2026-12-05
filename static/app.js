const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = n => n == null ? 'Unknown' : `$${Number(n).toFixed(2)}`;
const slots = ['breakfast', 'lunch', 'dinner'];
const dayNames = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
let catalog, recipes, meals = [], proposal = null, assessment = null, busy = false, suggested = null;
let planCalendar = {};
let trainingSettings = {};

async function api(url, body) {
  const response = await fetch(url, body === undefined ? {} : {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const data = await response.json();
  if (response.status === 401) location.replace('/login');
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail || data));
  return data;
}
function notice(message, kind='') { $('notice').textContent=message; $('notice').className=kind; }
function markDirty() {
  proposal=null; assessment=null; $('approve').disabled=true;
  $('plan-state').textContent='Draft · changes need checking';
  ['cost','calories','protein'].forEach(id=>$(id).textContent='—');
  $('checks').textContent='Your inputs changed. Check the menu to refresh all totals.';
  $('groceries').innerHTML='<tr><td colspan="5">Recheck the menu to refresh this list.</td></tr>';
  $('trace').textContent='This edited draft has not been checked.';
}
function setBusy(value) {
  busy=value;
  document.querySelectorAll('button,input,select,textarea').forEach(el => el.disabled=value);
  if (!value) $('approve').disabled=!proposal?.assessment?.passed;
  if (typeof refreshPhotoControls === 'function') refreshPhotoControls();
}
async function run(action) {
  if(busy) return;
  try { const pending=action(); setBusy(true); await pending; } catch(error) { notice(error.message,'error'); }
  finally { setBusy(false); }
}
function profile() {
  if(!$('profile-form').reportValidity()) throw new Error('Please check the highlighted target fields.');
  for(const el of document.querySelectorAll('#menu-body input')) if(!el.reportValidity()) throw new Error('Meal portions must be between 0.25 and 4 servings.');
  const pantry=[],prices={},excluded=[];
  for(const [id,ingredient] of Object.entries(catalog.ingredients)) {
    const row=document.querySelector(`[data-ingredient="${CSS.escape(id)}"]`);
    const q=row.querySelector('.stock'),p=row.querySelector('.price');
    if(!q.reportValidity() || !p.reportValidity()) throw new Error('Pantry amounts and prices must be nonnegative.');
    if(Number(q.value)>0) pantry.push({ingredient_id:id,quantity:Number(q.value),unit:ingredient.unit});
    if(p.value!=='' && (ingredient.price_per_unit == null || Number(p.value)!==ingredient.price_per_unit)) prices[id]=Number(p.value);
    if(row.querySelector('.exclude').checked) excluded.push(id);
  }
  return {budget:Number($('budget').value),kcal_min:Number($('kcal_min').value),kcal_max:Number($('kcal_max').value),
    protein_min:Number($('protein_min').value),max_minutes:$('max_minutes').value?Number($('max_minutes').value):null,
    allergens:[...document.querySelectorAll('#allergens input:checked')].map(i=>i.value),excluded_ingredients:excluded,
    cuisine_preference:$('cuisine_preference').value,preferences:$('preferences').value,pantry,prices,...trainingSettings};
}
function applyProfile(p) {
  trainingSettings=Object.fromEntries(['training_days','training_targets','rest_targets'].filter(k=>p[k]!==undefined).map(k=>[k,p[k]]));
  if (typeof clearPhotoReview === 'function') clearPhotoReview();
  for(const id of ['budget','kcal_min','kcal_max','protein_min','max_minutes','cuisine_preference','preferences']) $(id).value=p[id]??'';
  document.querySelectorAll('#allergens input').forEach(i=>i.checked=(p.allergens||[]).includes(i.value));
  for(const [id,ingredient] of Object.entries(catalog.ingredients)) {
    const row=document.querySelector(`[data-ingredient="${CSS.escape(id)}"]`);
    row.querySelector('.stock').value=p.pantry?.find(i=>i.ingredient_id===id)?.quantity||0;
    row.querySelector('.price').value=p.prices?.[id]??ingredient.price_per_unit??'';
    row.querySelector('.exclude').checked=(p.excluded_ingredients||[]).includes(id);
  }
}
function standaloneRecipe(r) {
  const policy=catalog.meal_quality_policy;
  return r.meal_types.length&&r.quantities_complete!==false&&(!policy||(policy.recipes[r.id]&&policy.recipes[r.id].standalone!==false));
}
function mealPortionDetails(meal) {
  const r=recipes[meal?.recipe_id]; if(!r)return '';
  const rule=catalog.meal_quality_policy?.recipes[r.id];
  const range=rule?`Meal range: ${rule.min}–${rule.max} source portions.`:'';
  return `<span class="meal-note">${esc(range)}</span><details class="meal-amounts"><summary>What to prepare for this meal</summary><p class="small">Source portions scale the recipe; they are not the number of people. Keep raw and cooked amounts distinct.</p><ul>${r.ingredients.map(i=>`<li>${Number((i.quantity*meal.servings/r.source_servings).toFixed(2))} ${esc(i.unit)} ${esc(catalog.ingredients[i.ingredient_id].name)}</li>`).join('')}</ul>${rule?`<p class="small">${esc(rule.note)}</p>`:''}${r.time_basis?`<p class="small">Time: ${esc(r.time_basis)}</p>`:''}</details>`;
}
function drawMenu() {
  $('menu-body').innerHTML=dayNames.map((name,index)=>`<tr><td>${name}</td>${slots.map(slot=>{
    const meal=meals.find(m=>m.day===index+1&&m.meal===slot);
    return `<td><select aria-label="${name} ${slot} recipe" data-day="${index+1}" data-slot="${slot}"><option value="">Choose recipe…</option>${catalog.recipes.filter(r=>r.meal_types.includes(slot)&&r.quantities_complete!==false).map(r=>`<option value="${esc(r.id)}" ${meal?.recipe_id===r.id?'selected':''}>${esc(r.title)}${standaloneRecipe(r)?'':' (side / reference)'}</option>`).join('')}</select><label class="portion"><input aria-label="${name} ${slot} servings" type="number" min="0.25" max="4" step="0.25" value="${meal?.servings||1}" data-day="${index+1}" data-slot="${slot}"> source portions</label><span class="meal-note">${meal&&recipes[meal.recipe_id]?`${Math.round(recipes[meal.recipe_id].nutrition_per_serving.kcal*meal.servings)} kcal · ${(recipes[meal.recipe_id].nutrition_per_serving.protein_g*meal.servings).toFixed(1)} g protein`:''}</span>${mealPortionDetails(meal)}</td>`;
  }).join('')}</tr>`).join('');
  $('menu-body').querySelectorAll('select,input').forEach(el=>el.addEventListener('change',()=>{
    const cell=el.closest('td'), id=cell.querySelector('select').value, serving=cell.querySelector('input');
    markDirty();
    if(!serving.reportValidity())return;
    const d=Number(el.dataset.day),s=el.dataset.slot;
    meals=meals.filter(m=>!(m.day===d&&m.meal===s));
    if(id)meals.push({day:d,meal:s,recipe_id:id,servings:Number(serving.value)});
    drawMenu();
  }));
}
function showAssessment(result) {
  assessment=result;
  $('cost').textContent=money(result.estimated_purchase_cost);
  const kcal=result.days.map(d=>d.kcal),protein=result.days.map(d=>d.protein_g);
  $('calories').textContent=`${Math.round(Math.min(...kcal))}–${Math.round(Math.max(...kcal))}`;
  $('protein').textContent=`${Math.round(Math.min(...protein))}–${Math.round(Math.max(...protein))} g`;
  $('checks').innerHTML=result.passed?'<p class="pass">Nutrition, budget, ingredient and meal-practicality checks pass. Review portions and taste before saving.</p>':`<strong>${result.violations.length} checks need attention</strong><ul>${result.violations.map(v=>`<li>${esc(v.message)}</li>`).join('')}</ul>`;
  if(result.meal_quality)$('checks').innerHTML+=`<p>${result.meal_quality.unique_recipes} different recipes · most repeated recipe: ${result.meal_quality.max_recipe_occurrences} meals · ${result.meal_quality.portion_violations} portions outside reviewed ranges.</p>`;
  $('checks').innerHTML+=`<details><summary>Data limits and preferences</summary><ul>${result.warnings.map(w=>`<li>${esc(w)}</li>`).join('')}</ul></details>`;
  $('groceries').innerHTML=result.groceries.map(g=>`<tr><td>${esc(g.name)}<span class="meal-note">${esc(g.price_basis)}</span></td><td>${g.required} ${esc(g.unit)}</td><td>${g.pantry_used}</td><td><strong>${g.to_buy} ${esc(g.unit)}</strong></td><td>${money(g.estimated_cost)}</td></tr>`).join('');
}
function showProposal(p) {
  planCalendar=p.week_start?{week_start:p.week_start,timezone:p.timezone,day_types:p.day_types||{}}:{};
  proposal=p;meals=p.meals;drawMenu();showAssessment(p.assessment);
  $('approve').disabled=!p.assessment.passed;
  $('plan-state').textContent=p.version?`Saved plan · version ${p.version}`:`${p.mode==='manual'?'Manual':'AI'} draft · not saved`;
  if(p.week_start)$('plan-state').textContent+=` · Week of ${p.week_start}`;
  else $('plan-state').textContent+=' · Undated legacy plan; checking creates a dated draft';
  $('trace').innerHTML=p.trace?.length?p.trace.map(t=>`<article><strong>Attempt ${t.attempt}</strong> · ${t.seconds}s · ${t.error?esc(t.error):t.assessment.passed?'checks passed':`${t.assessment.violations.length} unmet checks`}${t.tool_event?`<p>Portion tool adjusted ${t.tool_event.changed_meals} meals without changing recipes.</p>`:''}${t.weekly_tool_event?`<p>Practical planning tool replaced ${t.weekly_tool_event.changed_recipes} recipe choices. ${esc(t.weekly_tool_event.reason)} Your confirmed targets stayed unchanged.</p>`:''}<details><summary>View model output and tool feedback</summary><pre>${esc(JSON.stringify({model_output:t.response,error:t.error,before_tool:t.before_tool?.violations,portion_tool:t.tool_event,weekly_tool:t.weekly_tool_event,final_feedback:t.assessment.violations},null,2))}</pre></details></article>`).join(''):'<p>No model was used for this draft.</p>';
}
function drawPantry() {
  $('pantry-body').innerHTML=Object.entries(catalog.ingredients).sort((a,b)=>a[1].name.localeCompare(b[1].name)).map(([id,i])=>`<tr data-ingredient="${esc(id)}"><td>${esc(i.name)}</td><td>${esc(i.unit)}</td><td><input class="stock" aria-label="${esc(i.name)} pantry quantity" type="number" min="0" step="any" value="0"></td><td><input class="price" aria-label="${esc(i.name)} unit price" type="number" min="0" step="any" value="${i.price_per_unit??''}"><span class="meal-note">Scenario unless edited</span></td><td><input class="exclude" aria-label="Exclude ${esc(i.name)}" type="checkbox"></td></tr>`).join('');
  $('pantry-body').querySelectorAll('input').forEach(el=>el.addEventListener('change',markDirty));
}
function drawRecipes() {
  const selectable=catalog.recipes.filter(standaloneRecipe);
  $('catalog-counts').textContent=`${selectable.length} standalone meal options · ${catalog.recipes.length-selectable.length} components / reference recipes · ${(catalog.reviewed_sources||[]).length} source review records`;
  $('recipe-list').innerHTML=catalog.recipes.map(r=>`<details><summary>${esc(r.title)} — ${standaloneRecipe(r)?'Standalone meal option':'Component / reference'}</summary><p class="recipe-meta">${r.source_servings} ${r.components?'defined meal':'source'} servings · ${r.minutes??'Unknown'} minutes · ${r.nutrition_per_serving.kcal} kcal / serving · ${r.nutrition_per_serving.protein_g} g protein / serving</p>${r.quantities_complete===false?'<p class="callout">Reference only: incomplete quantities. Excluded from meal planning.</p>':''}<p>Listed / conservatively flagged allergens: ${esc(r.allergens.join(', ')||'None listed')}</p><p>${esc(r.nutrition_basis||'Source-reported per-serving label')}</p><p class="small">${esc(catalog.meal_quality_policy?.recipes[r.id]?.note||'')}</p><p class="small">${esc(r.data_notes||'')}</p>${r.time_basis?`<p class="small">Time: ${esc(r.time_basis)}</p>`:''}<ul>${r.ingredients.map(i=>`<li>${Number(i.quantity.toFixed(4))} ${esc(i.unit)} ${esc(catalog.ingredients[i.ingredient_id].name)}</li>`).join('')}</ul><ol>${r.instructions.map(s=>`<li>${esc(s)}</li>`).join('')}</ol><a href="${esc(r.source_url)}" target="_blank" rel="noopener noreferrer">Read original recipe</a></details>`).join('');
  $('source-review-list').innerHTML=(catalog.reviewed_sources||[]).map(r=>`<details data-review-id="${esc(r.id)}"><summary>${esc(r.title||r.id)} — ${esc(r.decision)}</summary><p>${esc(r.review_notes)}</p><p>Planning options: ${esc((r.planning_ids||r.production_ids||[]).map(id=>recipes[id]?.title||id).join('; ')||'Not eligible')}</p><ul>${(r.raw_ingredients||[]).map(line=>`<li>${esc(line)}</li>`).join('')}</ul><a href="${esc(r.source_url)}" target="_blank" rel="noopener noreferrer">Source</a></details>`).join('');
}

function download(name, content, type) {
  const a=document.createElement('a'),url=URL.createObjectURL(new Blob([content],{type}));
  a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
document.querySelectorAll('.tab').forEach(button=>button.addEventListener('click',()=>{
  document.querySelectorAll('.tab').forEach(b=>b.classList.toggle('active',b===button));
  for(const tab of ['plan','pantry','recipes'])$(tab+'-view').hidden=tab!==button.dataset.tab;
}));
$('profile-form').addEventListener('change',markDirty);
$('profile-form').addEventListener('submit',e=>{e.preventDefault();run(async()=>{
  const p=profile();notice('Planning with the configured AI… The assistant may revise twice after checking. This can take a few minutes.');
  const result=await api('/api/proposals',{profile:p});showProposal(result);
  notice(result.assessment.passed?'Draft ready. Review the menu and confirm to save.':'The assistant could not satisfy every target. Review the checks; your targets were not changed.',result.assessment.passed?'success':'error');
});});
$('starter').onclick=()=>{
  planCalendar={};
  meals=[];for(let day=1;day<=7;day++)for(const slot of slots){const options=catalog.recipes.filter(r=>r.meal_types.includes(slot)&&standaloneRecipe(r));if(options.length){const r=options[(day-1+(slot==='dinner'?1:0))%options.length];meals.push({day,meal:slot,recipe_id:r.id,servings:catalog.meal_quality_policy?.recipes[r.id]?.preferred||1});}}
  markDirty();drawMenu();notice('Editable starter filled without AI. Adjust recipes and portions, then check.');
};
$('check').onclick=()=>run(async()=>{const result=await api('/api/proposals/manual',{profile:profile(),meals,...planCalendar});showProposal(result);notice(result.assessment.passed?'Checks passed. Review and confirm to save.':'Some targets are unmet. Edit the menu or explicitly adjust your form.',result.assessment.passed?'success':'error');});
$('approve').onclick=()=>run(async()=>{if(!proposal)return;const saved=await api(`/api/proposals/${proposal.id}/approve`,{confirm:true});showProposal(saved);notice('Plan saved. Pantry quantities are unchanged.','success');});
$('load-saved').onclick=()=>run(async()=>{const saved=await api('/api/plans/latest');if(!saved){notice('No saved plan yet. Build, check and confirm a draft first.');return;}applyProfile(saved.profile);showProposal(saved);notice('Loaded your last confirmed plan.','success');});
$('interpret').onclick=()=>run(async()=>{notice('Reading your request with the configured AI…');const result=await api('/api/interpret',{text:$('preferences').value});suggested=result.suggested_fields;$('interpret-result').textContent=JSON.stringify(suggested,null,2);$('interpret-dialog').showModal();notice('Review suggested form changes before applying.');});
$('cancel-interpret').onclick=()=>$('interpret-dialog').close();
$('apply-interpret').onclick=()=>{for(const k of ['budget','protein_min','max_minutes','cuisine_preference'])if(suggested[k]!=null&&suggested[k]!=='')$(k).value=suggested[k];document.querySelectorAll('#allergens input').forEach(i=>{if(suggested.allergens.includes(i.value))i.checked=true;});$('interpret-dialog').close();markDirty();notice('Suggested fields applied. Review the confirmed form, then plan.');};
$('export').onclick=()=>{if(!proposal){notice('Check this draft before exporting.','error');return;}download('pantrypilot-plan.json',JSON.stringify(proposal,null,2),'application/json');};
$('csv').onclick=()=>{if(!assessment){notice('Check the menu before exporting groceries.','error');return;}const quote=v=>'"'+String(v??'').replaceAll('"','""')+'"';const rows=[['Ingredient','Unit','Required','Pantry used','To buy','Estimated USD','Price basis'],...assessment.groceries.map(g=>[g.name,g.unit,g.required,g.pantry_used,g.to_buy,g.estimated_cost,g.price_basis])];download('pantrypilot-groceries.csv',rows.map(r=>r.map(quote).join(',')).join('\r\n'),'text/csv');};
async function init(){
  catalog=await api('/api/catalog');recipes=Object.fromEntries(catalog.recipes.map(r=>[r.id,r]));
  $('allergens').innerHTML=['milk','egg','fish','shellfish','tree_nut','peanut','wheat','soy','sesame'].map(a=>`<label><input type="checkbox" value="${a}">${a.replace('_',' ')}</label>`).join('');
  drawPantry();drawRecipes();drawMenu();
  const saved=await api('/api/plans/latest');if(saved){applyProfile(saved.profile);showProposal(saved);}
  const status=await api('/api/model-status');$('model-status').textContent=status.provider==='BigModel'?(status.configured?'GLM API configured · connection checked on use':'GLM key missing · manual tools ready'):(status.ready?'Local assistant ready':'Assistant offline · manual tools ready');
  $('ai-data-notice').textContent=status.provider==='BigModel'?'AI actions send your request, confirmed planning profile and candidate recipe data to BigModel. Review proposed changes before applying. Manual tools work without AI.':'Local Qwen comparison mode. Requests stay with the configured local model server.';
}
init().catch(e=>notice(e.message,'error'));
