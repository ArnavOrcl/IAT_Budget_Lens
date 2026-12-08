/* Live server-sent events only. No timers advance or simulate tool use. */
const baseExecutionNodes={
 request:{x:175,y:12,w:170,title:'Your question',subtitle:'Selected month + request'},
 iat:{x:175,y:110,w:170,title:'IAT pipeline',subtitle:'Initialize native REACT graph'},
 qwen:{x:175,y:208,w:170,title:'Local Qwen',subtitle:'Choose next investigation'},
 query_spending:{x:8,y:330,w:156,title:'Query spending',subtitle:'query_spending'},
 compare_periods:{x:182,y:330,w:156,title:'Compare periods',subtitle:'compare_periods'},
 inspect_transactions:{x:356,y:330,w:156,title:'Inspect records',subtitle:'inspect_transactions'},
 python:{x:175,y:468,w:170,title:'Python findings',subtitle:'Calculate + format evidence'},
 response:{x:175,y:568,w:170,title:'Your answer',subtitle:'Summary + evidence cards'}
};
const baseExecutionEdges={
 request_iat:'M260 80 V110',iat_qwen:'M260 178 V208',
 qwen_query_spending:'M240 276 V300 H86 V330',qwen_compare_periods:'M260 276 V330',qwen_inspect_transactions:'M280 276 V300 H434 V330',
 query_spending_qwen:'M8 364 H2 V242 H175',compare_periods_qwen:'M182 364 H170 V260 H175',inspect_transactions_qwen:'M512 364 H518 V242 H345',
 query_spending_python:'M86 398 V432 H240 V468',compare_periods_python:'M260 398 V468',inspect_transactions_python:'M434 398 V432 H280 V468',
 iat_python:'M175 144 H142 V502 H175',python_response:'M260 536 V568'
};
let executionState={};
const executionTools=['query_spending','compare_periods','inspect_transactions','simulate_budget','evaluate_goal'];
const executionCurrency=new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR',maximumFractionDigits:2});
let executionNodes=baseExecutionNodes;
let executionLastTool=null;
let executionReceipts=new Map();
function diagramShape(tag,attrs={},text,parent){
 const node=document.createElementNS('http://www.w3.org/2000/svg',tag);
 for(const [key,value] of Object.entries(attrs))node.setAttribute(key,String(value));
 if(text!==undefined)node.textContent=text;if(parent)parent.append(node);return node;
}
function horizontalLayout(nodes,planning,planningTool){
 const tools=['query_spending','compare_periods','inspect_transactions'];
 if(planning)tools.push(planningTool);
 const layout={
  request:{...nodes.request,x:12,y:164}, iat:{...nodes.iat,x:210,y:164},
  qwen:{...nodes.qwen,x:408,y:164}, python:{...nodes.python,x:832,y:164},
  response:{...nodes.response,x:1030,y:164}
 };
 const edges={request_iat:'M182 198 H210',iat_qwen:'M380 198 H408',
  iat_python:'M295 232 V408 H917 V232',python_response:'M1002 198 H1030'};
 for(const [index,name] of tools.entries()){
  const y=(planning?14:64)+index*100;
  layout[name]={...nodes[name],x:640,y};
  const outgoing=176+index*9, returning=211+index*5;
  const target=182+index*10;
  edges['qwen_'+name]=`M578 ${outgoing} C610 ${outgoing} 608 ${y+24} 640 ${y+24}`;
  edges[name+'_qwen']=`M640 ${y+46} C608 ${y+46} 610 ${returning} 578 ${returning}`;
  edges[name+'_python']=`M796 ${y+34} C814 ${y+34} 814 ${target} 832 ${target}`;
 }
 return {nodes:layout,edges};
}
function resetIatDiagram(starting=false,action='chat'){
 const root=document.getElementById('iat-live-graph');if(!root)return;
 root.replaceChildren();executionState={};executionLastTool=null;executionReceipts=new Map();
 const planning=action!=='chat', goal=action==='goal';
 const planningTool=goal?'evaluate_goal':'simulate_budget';
 executionNodes=planning?{...baseExecutionNodes,
  request:{...baseExecutionNodes.request,title:goal?'Set financial goal':'Optimize budget',subtitle:goal?'Target + deadline + income':'Month + protected categories'},
  [planningTool]:{x:182,y:448,w:156,title:goal?'Evaluate goal':'Simulate budget',subtitle:planningTool},
  python:{...baseExecutionNodes.python,y:586},
  response:{...baseExecutionNodes.response,y:686,subtitle:goal?'Monthly savings roadmap':'Verified recovery plan'}
 }:baseExecutionNodes;
 let edges=planning?{...baseExecutionEdges,
  ['qwen_'+planningTool]:'M300 276 H350 V420 H306 V448',
  [planningTool+'_qwen']:'M182 482 H170 V270 H175',
  query_spending_python:'M86 398 V550 H240 V586',
  compare_periods_python:'M260 398 V425 H356 V550 H280 V586',
  inspect_transactions_python:'M434 398 V550 H280 V586',
  [planningTool+'_python']:'M260 516 V586',
  iat_python:'M175 144 H142 V620 H175',
  python_response:'M260 654 V686'
 }:baseExecutionEdges;
 const horizontal=root.dataset.layout==='horizontal';
 if(horizontal){
  const layout=horizontalLayout(executionNodes,planning,planningTool);
  executionNodes=layout.nodes;
  edges=layout.edges;
 }
 const svg=diagramShape('svg',{viewBox:horizontal?'0 0 1212 422':planning?'0 0 520 774':'0 0 520 656',role:'img','aria-label':'Live IAT workflow showing actual model calls, tool runs and Python results.'},undefined,root);
 const defs=diagramShape('defs',{},undefined,svg);
 const marker=diagramShape('marker',{id:'execution-arrow',viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:5,markerHeight:5,orient:'auto-start-reverse'},undefined,defs);
 diagramShape('path',{d:'M0 0 L10 5 L0 10 Z',fill:'context-stroke'},undefined,marker);
 for(const [id,d] of Object.entries(edges)){
  const branch=horizontal&&!['request_iat','iat_qwen','python_response'].includes(id);
  const returns=branch&&id.endsWith('_qwen');
  diagramShape('path',{d,id:'edge-'+id,class:'execution-edge'+(branch?' execution-branch':'')+(returns?' execution-return':''),'marker-end':'url(#execution-arrow)'},undefined,svg);
 }
 for(const [id,node] of Object.entries(executionNodes)){
  const group=diagramShape('g',{id:'execution-node-'+id,class:'execution-node waiting',transform:`translate(${node.x} ${node.y})`},undefined,svg);
  diagramShape('rect',{width:node.w,height:68,rx:14,class:'execution-node-bg'},undefined,group);
  diagramShape('text',{x:12,y:24,class:'execution-node-title'},node.title,group);
  diagramShape('text',{x:12,y:42,class:'execution-node-subtitle'},node.subtitle,group);
  diagramShape('text',{x:12,y:57,class:'execution-node-state'},'Not started',group);
  const badge=diagramShape('g',{class:'execution-badge',visibility:'hidden',transform:`translate(${node.w-42} -10)`},undefined,group);
  diagramShape('rect',{width:48,height:20,rx:10},undefined,badge);
  diagramShape('text',{x:24,y:14,'text-anchor':'middle'},'',badge);
  executionState[id]={numbers:[],state:'waiting'};
 }
 document.getElementById('execution-event-log')?.replaceChildren();
 document.getElementById('execution-live-status').textContent=starting?'Waiting for the server to accept this request…':'Run an explanation to watch actual execution.';
}
function updateIatDiagram(event){
 if(event.type!=='step'||!executionNodes[event.node])return;
 const {node,state}=event,entry=executionState[node],group=document.getElementById('execution-node-'+node);
 entry.state=state;group.setAttribute('class','execution-node '+state);
 document.querySelectorAll('.execution-edge.running').forEach(edge=>{if(state==='completed')edge.classList.add('completed');if(state==='error')edge.classList.add('failed');edge.classList.remove('running')});
 const activate=id=>document.getElementById('edge-'+id)?.classList.add('running');
 if(state==='started'){
  if(node==='iat')activate('request_iat');
  else if(node==='qwen')activate(executionLastTool?executionLastTool+'_qwen':'iat_qwen');
  else if(executionTools.includes(node))activate('qwen_'+node);
  else if(node==='python'){
   const used=executionTools.filter(name=>executionState[name]?.numbers.length);
   if(used.length)used.forEach(name=>activate(name+'_python'));else activate('iat_python');
  }
 }
 let detail=state==='started'?'Running…':state==='completed'?'Completed':'Failed';
 if(node==='qwen'&&event.call)detail=(state==='started'?'Planning':'Finished')+' · call '+event.call;
 if(event.completion_number){
  entry.numbers.push(event.completion_number);
  const badge=group.querySelector('.execution-badge'),numbers=entry.numbers.join('·');
  const width=Math.max(48,numbers.length*6+12);
  badge.setAttribute('visibility','visible');
  badge.setAttribute('transform',`translate(${executionNodes[node].w-width+6} -10)`);
  badge.querySelector('rect').setAttribute('width',width);
  badge.querySelector('text').setAttribute('x',width/2);
  badge.querySelector('text').textContent=numbers;
 }
 if(event.receipt){
  executionLastTool=node;executionReceipts.set(event.receipt.receipt_id,event.receipt);
  const receipts=document.getElementById('tools');
  if(receipts)receipts.textContent=JSON.stringify([...executionReceipts.values()],null,2);
  detail=(state==='error'?'Failed':'Completed')+' · '+event.receipt.receipt_id;
 }
 group.querySelector('.execution-node-state').textContent=detail;
 if(node==='response')document.getElementById('edge-python_response')?.classList.add('completed');
 const message=executionNodes[node].title+' — '+detail;
 document.getElementById('execution-live-status').textContent=message;
 const log=document.getElementById('execution-event-log');
 if(!log)return;
 const item=document.createElement('li');
 const observation=event.receipt?.result;
 let summary=event.observation??'';
 if(event.selected_tool)summary=event.selected_tool==='DONE'?'Agent chose to finish':'Selected '+(executionNodes[event.selected_tool]?.title??event.selected_tool);
 if(observation)summary=observation.status==='SIMULATED'
  ? (observation.target_met?'Monthly budget target met':executionCurrency.format(observation.remaining_gap_paise/100)+' over budget after cuts')+' · '+executionCurrency.format(observation.savings_paise/100)+' saved'
  : observation.message??observation.status;
 if(observation?.status==='GOAL_EVALUATED')summary=observation.target_met
  ? 'Target feasible at '+executionCurrency.format(observation.monthly_capacity_paise/100)+' per month'
  : executionCurrency.format(observation.target_gap_paise/100)+' short by the deadline';
 const elapsed=event.elapsed_seconds.toFixed(2)+'s';
 if(log.classList.contains('iat-timeline')){
  item.dataset.state=state;
  const marker=document.createElement('span');
  marker.className='iat-event-marker';
  if(event.completion_number)marker.textContent='#'+event.completion_number;
  else{
   marker.textContent='•';
   marker.setAttribute('aria-hidden','true');
  }
  const content=document.createElement('div');
  const title=document.createElement('strong');
  title.textContent=executionNodes[node].title;
  const detailLine=document.createElement('span');
  detailLine.className='iat-event-detail';
  detailLine.textContent=detail;
  content.append(title,detailLine);
  if(summary){
   const note=document.createElement('span');
   note.className='iat-event-note';
   note.textContent=summary;
   content.append(note);
  }
  const time=document.createElement('span');
  time.className='iat-event-time';
  time.textContent=elapsed;
  item.append(marker,content,time);
 }else{
  item.textContent=(event.completion_number?'#'+event.completion_number+' · ':'')+message+' · '+elapsed+(summary?' · '+summary:'');
 }
 log.prepend(item);
}
function finishIatDiagram(status){
 document.querySelectorAll('.execution-edge.running').forEach(edge=>edge.classList.remove('running'));
 for(const [id,entry] of Object.entries(executionState)){
  const node=document.getElementById('execution-node-'+id);
  if(entry.state==='waiting')node.querySelector('.execution-node-state').textContent='Not called';
  else if(entry.state==='started'){
   node.setAttribute('class','execution-node error');node.querySelector('.execution-node-state').textContent='Interrupted';
  }
 }
 document.getElementById('execution-live-status').textContent=status==='COMPLETE'?'Finished. Numbered nodes completed in the order shown.':status==='PARTIAL'?'Partially completed. Only finished steps have completion numbers.':status==='CLARIFICATION'?'More information is needed before planning can start.':status==='EVIDENCE_ONLY'?'No verified plan or investigation was completed.':'Connection or execution failed. Unconfirmed steps remain unnumbered.';
}
async function streamInvestigation(payload,signal,path='/chat/stream'){
 const trace=iatRunTrace.record({'/chat/stream':'Spending explanation','/optimize/stream':'Optimize My Budget','/goal/stream':'Set Financial Goal'}[path]);
 try{
  const result=await consumeInvestigation(payload,signal,path,trace);
  trace.finish(result.status);
  return result;
 }catch(error){
  trace.finish(error.name==='AbortError'?'INTERRUPTED':'ERROR');
  throw error;
 }
}
async function consumeInvestigation(payload,signal,path,trace){
 const response=await fetch(path,{method:'POST',signal,headers:{'Content-Type':'application/json','Accept':'text/event-stream'},body:JSON.stringify(payload)});
 if(!response.ok){
  const error=Error('Request failed ('+response.status+'). '+await response.text());
  error.status=response.status;
  throw error;
 }
 if(!response.body)throw Error('This browser did not expose the execution stream.');
 const reader=response.body.getReader(),decoder=new TextDecoder();let buffer='',result=null;
 function consume(line){
  if(!line.trim()||line.startsWith(':'))return;
  if(!line.startsWith('data:'))return;
  const event=JSON.parse(line.slice(5).trimStart());
  if(event.type==='step'){
   trace.step(event);
   updateIatDiagram(event);
  }
  else if(event.type==='result')result=event.data;
  else if(event.type==='stream_error')throw Error(event.message);
 }
 try{
  while(true){const {value,done}=await reader.read();buffer+=decoder.decode(value||new Uint8Array(),{stream:!done});
   let boundary;while((boundary=buffer.indexOf('\n'))>=0){consume(buffer.slice(0,boundary));buffer=buffer.slice(boundary+1)}
   if(done)break;
  }
  if(buffer.trim())consume(buffer);
 }finally{await reader.cancel().catch(()=>{});reader.releaseLock()}
 if(!result)throw Error('The connection ended before a final result was received.');
 return result;
}
if(document.getElementById('iat-live-graph')?.dataset.layout!=='horizontal')iatRunTrace.answerRequests();
resetIatDiagram();
