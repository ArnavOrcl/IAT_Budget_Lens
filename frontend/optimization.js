function resetOptimization(){
 const report=$('optimization-report'),status=$('optimization-status');
 report.replaceChildren();
 status.textContent='';
 report.hidden=status.hidden=true;
}

function renderProposedActions(root,plan){
 const monthFormat=new Intl.DateTimeFormat('en-IN',{month:'short',year:'numeric',timeZone:'UTC'});
 const section=element('section','',root,'recovery-evidence');
 element('h3','Proposed actions and evidence',section);
 const list=element('ul','',section,'recovery-action-list');
 list.setAttribute('role','list');
 for(const action of [...plan.actions].sort((a,b)=>b.savings_paise-a.savings_paise)){
  const row=element('li','',list,'recovery-action');
  element('span','↗',row,'recovery-action-icon').setAttribute('aria-hidden','true');
  const info=element('div','',row,'recovery-action-info');
  element('strong',action.merchant,info);
  const instruction=element('p','',info,'recovery-action-instruction');
  element('span',action.category,instruction,'recovery-action-category');
  instruction.append(' · Skip or defer '+action.count+' '+(action.count===1?'purchase':'purchases'));
  if(action.transaction_ids.length){
   const refs=element('div','',info,'recovery-transaction-refs');
   for(const id of action.transaction_ids)element('code',id,refs);
  }
  const amount=element('div','',row,'recovery-action-savings');
  element('strong',money(action.savings_paise),amount);
  element('small','Potential savings',amount);
 }
 const affected=new Set(plan.actions.map(action=>action.category));
 const categories=plan.categories.filter(category=>affected.has(category.category)&&category.prior_months.length);
 if(!categories.length)return;
 const history=element('details','',section,'recovery-detail');
 element('summary','Recent spending history',history);
 const months=[...new Set(categories.flatMap(category=>category.prior_months.map(row=>row.month)))].sort();
 const columns=[{label:'Category'},...months.map(month=>({
  label:monthFormat.format(new Date(month+'-01T00:00:00Z')),numeric:true
 }))];
 const rows=categories.map(category=>{
  const actuals=new Map(category.prior_months.map(row=>[row.month,row.actual_paise]));
  return [category.category,...months.map(month=>actuals.has(month)?money(actuals.get(month)):'—')];
 });
 evidenceTable(history,'Actual spending by category',columns,rows);
}

function renderOptimization(result){
 const root=$('optimization-report');
 root.hidden=false;
 const titles={
  TARGET_MET:'Proposed plan meets the monthly budget',
  GAP_REMAINS:'Proposed plan reduces the budget gap',
  WITHIN_BUDGET:'Selected month is within budget',
  NO_VERIFIED_PLAN:'No budget recovery plan was verified'
 };
 element('h3',titles[result.outcome],root);
 const summary='Actual spending '+money(result.actual_paise)+' against a budget of '+money(result.budget_paise)+'.';
 element('p',summary,root);
 if(result.plan){
  const plan=result.plan.result;
  element('p','Potential savings '+money(plan.savings_paise)+' · Projected spending '+money(plan.projected_spending_paise)+' · Remaining net budget gap '+money(plan.remaining_gap_paise)+'.',root);
  const numeric=label=>({label,numeric:true});
  evidenceTable(root,'Current allocations and proposed spending targets',[
   {label:'Category'},numeric('Budget'),numeric('Actual'),numeric('Proposed'),numeric('Savings')
  ],plan.categories.map(c=>[c.category,money(c.budget_paise),money(c.actual_paise),money(c.proposed_paise),money(c.savings_paise)]));
  renderProposedActions(root,plan);
  if(plan.category_overages_paise>0)element('p','Individual category overages total '+money(plan.category_overages_paise)+' before underspend offsets.',root);
 }
 if(result.simulations){
  const details=element('details','',root,'recovery-detail');
  element('summary','Tested proposals ('+result.simulations+')',details);
  const list=element('ul','',details,'recovery-proposals');
  list.setAttribute('role','list');
  for(const receipt of result.tools.filter(r=>r.result.status==='SIMULATED')){
   const plan=receipt.result;
   const proposal=element('li','',list);
   const header=element('div','',proposal,'recovery-proposal-header');
   element('strong','Proposal '+receipt.receipt_id,header);
   element('strong',money(plan.savings_paise)+' potential savings',header,'recovery-proposal-savings');
   element('p',plan.target_met?'Budget target met':money(plan.remaining_gap_paise)+' still over budget',
    proposal,plan.target_met?'recovery-target-met':'recovery-target-gap');
   const cuts=element('ul','',proposal,'recovery-proposal-cuts');
   for(const action of plan.actions)element('li',action.count+' × '+action.merchant,cuts);
  }
 }
 if(result.protected_categories.length)element('p','Protected by your preferences · '+result.protected_categories.join(', '),root);
 const assumptions=element('details','',root,'recovery-detail');
 element('summary','Scenario assumptions',assumptions);
 const list=element('ul','',assumptions,'recovery-assumptions');
 for(const assumption of result.assumptions)element('li',assumption,list);
}

async function runOptimization(){
 resetOptimization();
 const status=$('optimization-status'),controller=new AbortController();
 const preferences=[...document.querySelectorAll('#optimization-panel .optimization-preferences input')];
 const controls=[$('optimize'),$('explain'),$('goal-submit'),$('month'),$('load'),...preferences];
 controls.forEach(control=>control.disabled=true);
 if($('iat-panel').hidden)$('iat-panel-toggle').click();
 resetIatDiagram(true,'optimize');
 $('iat-run-status').textContent='Running';
 $('tools').textContent='Waiting for actual tool receipts.';
 status.hidden=false;
 status.textContent='Investigating recovery options with local Qwen…';
 const deadline=setTimeout(()=>controller.abort(),390000);
 try{
  const result=await streamInvestigation({month:$('month').value,
   protected_categories:preferences.filter(input=>input.checked).map(input=>input.value)
  },controller.signal,'/optimize/stream');
  renderOptimization(result);
  $('tools').textContent=result.tools.length?JSON.stringify(result.tools,null,2):'No tool receipts were returned.';
  $('iat-run-status').textContent={COMPLETE:'Complete',PARTIAL:'Partial',EVIDENCE_ONLY:'Overview only'}[result.status];
  finishIatDiagram(result.status);
  status.textContent=result.error??(result.termination==='attempt_limit'?'Tool limit reached. The report shows verified results.':'Optimization finished.');
 }catch(error){
  finishIatDiagram('ERROR');
  $('iat-run-status').textContent='Request failed';
  status.textContent=error.name==='AbortError'
   ? 'Budget optimization exceeded the browser wait limit.'
   : error.status===404
    ? 'This server has not loaded the budget optimization route. Restart Uvicorn from the BudgetDeviationInvestigator folder, then try again.'
    : error.message;
 }finally{
  clearTimeout(deadline);
  controls.forEach(control=>control.disabled=false);
 }
}
