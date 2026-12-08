function renderGoal(result){
 const root=$('goal-report');
 root.replaceChildren();
 root.hidden=false;
 if(result.outcome==='ALREADY_FUNDED'){
  element('h3','Your goal is already funded',root);
  return;
 }
 if(!result.plan){
  element('h3','No savings strategy was verified',root);
  return;
 }
 const plan=result.plan.result, goal=result.goal;
 element('h3',plan.target_met?'Goal feasible under this plan':'Target falls short under this plan',root);
 element('p',money(goal.target_paise)+' target by '+goal.deadline+' · '+money(goal.saved_paise)+' already saved',root);
 element('p','Monthly contribution required '+money(plan.monthly_required_paise)+' · Estimated monthly capacity '+money(plan.monthly_capacity_paise),root);
 if(plan.cashflow_deficit_paise)element('p','Estimated monthly cash-flow shortfall '+money(plan.cashflow_deficit_paise),root);
 if(!plan.target_met){
  element('p','Estimated balance by the deadline '+money(plan.attainable_paise)+' · Target shortfall '+money(plan.target_gap_paise),root);
  if(plan.attainable_paise>0)element('p','Alternative target by '+goal.deadline+' · '+money(plan.attainable_paise),root);
  if(plan.alternative_deadline)element('p','Estimated deadline for the original target · '+plan.alternative_deadline,root);
 }
 if(plan.actions.length){
  element('h3','Monthly spending changes',root);
  const list=element('ul','',root,'optimization-evidence');
  for(const cut of plan.actions)element('li','Skip '+cut.count+' × '+cut.merchant+' · '+money(cut.savings_paise)+' per month · '+cut.transaction_ids.join(', '),list);
 }
 evidenceTable(root,'Monthly savings roadmap',[{label:'Month'},{label:'Contribution',numeric:true},{label:'Goal balance',numeric:true}],
  plan.roadmap.map(row=>[row.month,money(row.contribution_paise),money(row.balance_paise)]));
 const details=element('details','',root);
 element('summary','Evidence and assumptions',details);
 element('p','Average monthly spending used · '+money(goal.baseline_expenses_paise)+' · '+result.history.map(row=>row.month+' '+money(row.actual_paise)).join(' · '),details);
 element('p','Housing, groceries and regular transit are protected. Recurring cut estimates use the lowest savings observed across the selected months. The plan assumes constant income and costs, with zero interest.',details);
 if(result.protected_categories.length)element('p','Also protected · '+result.protected_categories.join(', '),details);
 if(result.evaluations>1){
  const trials=element('details','',root);
  element('summary','Tested strategies ('+result.evaluations+')',trials);
  const list=element('ol','',trials,'optimization-evidence');
  for(const receipt of result.tools.filter(item=>item.result.status==='GOAL_EVALUATED')){
   const trial=receipt.result;
   const changes=trial.actions.map(cut=>cut.count+' × '+cut.merchant).join(', ')||'Current spending';
   element('li',changes+' · '+money(trial.monthly_capacity_paise)+' per month · '+
    (trial.target_met?'Target feasible':money(trial.target_gap_paise)+' short'),list);
  }
 }
}

async function runGoal(event){
 event.preventDefault();
 const form=event.currentTarget, fields=new FormData(form), status=$('goal-status');
 const paise=name=>Math.round(Number(fields.get(name))*100);
 const payload={month:$('month').value, target_paise:paise('target_paise'), deadline:fields.get('deadline'),
  income_paise:fields.get('income_paise')===''?null:paise('income_paise'), saved_paise:paise('saved_paise'),
  other_commitments_paise:paise('other_commitments_paise'), protected_categories:fields.getAll('protect')};
 const controls=[$('optimize'),$('explain'),$('month'),$('load'),...form.elements];
 for(const control of controls)control.disabled=true;
 $('goal-report').hidden=true;
 status.hidden=false;
 status.textContent='Checking your savings goal…';
 if($('iat-panel-toggle').getAttribute('aria-expanded')!=='true')$('iat-panel-toggle').click();
 resetIatDiagram(true,'goal');
 $('iat-run-status').textContent='Running';
 $('tools').textContent='Waiting for actual tool receipts.';
 const controller=new AbortController(), deadline=setTimeout(()=>controller.abort(),390000);
 try{
  const result=await streamInvestigation(payload,controller.signal,'/goal/stream');
  finishIatDiagram(result.status);
  $('tools').textContent=result.tools.length?JSON.stringify(result.tools,null,2):'No tool receipts were returned.';
  if(result.status==='CLARIFICATION'){
   status.textContent=result.clarification;
   $('iat-run-status').textContent='Input needed';
  }else{
   renderGoal(result);
   status.textContent=result.error??(result.termination==='attempt_limit'?'Tool limit reached. Showing verified results.':'');
   status.hidden=!status.textContent;
   $('iat-run-status').textContent={COMPLETE:'Complete',PARTIAL:'Partial',EVIDENCE_ONLY:'No verified plan'}[result.status];
  }
 }catch(error){
  finishIatDiagram('ERROR');
  $('iat-run-status').textContent='Request failed';
  status.textContent=error.status===404?'Restart Uvicorn to load the financial goal route.':
   error.name==='AbortError'?'The savings investigation exceeded the browser wait limit.':error.message;
 }finally{
  clearTimeout(deadline);
  for(const control of controls)control.disabled=false;
  if($('iat-run-status').textContent==='Input needed')form.elements.income_paise.focus();
 }
}
