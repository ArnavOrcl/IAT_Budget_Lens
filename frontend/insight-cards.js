/* Present Python-verified findings with progressive detail; no model work. */
function resetFriendlyFindings(){
 document.getElementById('friendly-findings').hidden=true;
 document.getElementById('friendly-findings').replaceChildren();
 document.getElementById('full-findings-details').hidden=true;
 document.getElementById('full-findings-details').open=false;
 document.getElementById('answer').hidden=false;
}
function renderFriendlyFindings(result){
 resetFriendlyFindings();
 const display=result.display;
 if(!display){$('answer').textContent=result.answer||result.error;$('label').textContent=result.explanation_label;return}
 $('answer').hidden=true;
 $('label').textContent=result.status==='COMPLETE'?'Investigation complete · Figures checked by Python':result.status==='PARTIAL'?'Some checks completed. Findings include the evidence available.':'Budget overview only · The AI investigation could not complete.';
 const root=$('friendly-findings');root.hidden=false;
 element('h3',display.headline,root,'friendly-headline');
 element('p',display.subheadline,root,'friendly-intro');
 if(display.investigation.length){
  const section=element('div','',root,'friendly-investigation');
  element('h4','What the investigation found',section);
  const list=element('ul','',section);display.investigation.forEach(text=>element('li',text,list));
 }
 const grid=element('div','',root,'finding-grid');
 for(const card of display.cards){
  const tile=element('article','',grid,'finding-card');
  const header=element('div','',tile,'finding-card-header');element('h4',card.category,header);
  const amount=element('div','',header,'finding-amount');element('strong','+'+card.over_budget,amount);element('small','over budget',amount);
  element('p',card.note,tile,'finding-note');
  const why=element('details','',tile,'finding-why');element('summary','Why?',why);
  const list=element('ul','',why);card.reasons.forEach(text=>element('li',text,list));
  const link=element('a','View transactions ↗',tile,'finding-link');link.href='#evidence-section';
  link.addEventListener('click',event=>{
   if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
   event.preventDefault();history.pushState(null,'','#evidence-section');showView('#evidence-section',true);
   const id='tables-'+card.category.toLowerCase().replace(/\s+/g,'-');
   const table=document.getElementById(id),bento=table?.closest('.category-bento');
   const button=bento?.querySelector('.bento-toggle button:last-child');
   if(button){button.click();bento.scrollIntoView({block:'start',behavior:'instant'});button.focus({preventScroll:true})}
  });
 }
 if(display.savings)element('p',display.savings,root,'friendly-savings');
 element('small',display.note,root,'friendly-footnote');
 $('full-findings').textContent=result.answer||'';
 $('full-findings-details').hidden=!result.answer;
}
