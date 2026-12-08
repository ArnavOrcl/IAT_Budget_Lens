const standaloneActions={'Optimize My Budget':'optimize','Set Financial Goal':'goal'};
const standaloneStatuses={RUNNING:'Running',COMPLETE:'Complete',PARTIAL:'Partial',
 EVIDENCE_ONLY:'Evidence only',CLARIFICATION:'Input needed',INTERRUPTED:'Interrupted',ERROR:'Request failed'};
let standaloneRun, standaloneSteps=0, standaloneStatus;

iatRunTrace.watch(run=>{
 const status=document.getElementById('iat-run-status');
 if(!run){
  document.getElementById('execution-live-status').textContent='Start an investigation in Budget Lens to watch it here.';
  return;
 }
 if(standaloneRun!==run.startedAt){
  standaloneRun=run.startedAt;
  standaloneSteps=0;
  standaloneStatus=undefined;
  resetIatDiagram(true,standaloneActions[run.action]??'chat');
  document.getElementById('tools').textContent='No tool receipts yet.';
 }
 run.steps.slice(standaloneSteps).forEach(updateIatDiagram);
 standaloneSteps=run.steps.length;
 status.textContent=standaloneStatuses[run.status]??run.status;
 if(run.status!==standaloneStatus&&run.status!=='RUNNING')finishIatDiagram(run.status);
 standaloneStatus=run.status;
});
