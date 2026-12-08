/* Keeps the latest observed run in the browser session and shares it with open viewers. */
const iatRunTrace=(()=>{
 const key='budget-lens-iat-run';
 const channel=typeof BroadcastChannel==='function'?new BroadcastChannel(key):null;
 function read(){
  try{return JSON.parse(sessionStorage.getItem(key));}catch{return null;}
 }
 let snapshot=read();
 function publish(){
  try{sessionStorage.setItem(key,JSON.stringify(snapshot));}catch{}
  channel?.postMessage({type:'snapshot',snapshot});
 }
 return {
  record(action){
   const run={action,startedAt:Date.now(),status:'RUNNING',steps:[]};
   snapshot=run;
   publish();
   return {
    step(event){run.steps.push(event);if(snapshot===run)publish();},
    finish(status){run.status=status;if(snapshot===run)publish();}
   };
  },
  answerRequests(){
   channel?.addEventListener('message',({data})=>{
    if(data?.type==='request'&&snapshot)channel.postMessage({type:'snapshot',snapshot});
   });
  },
  watch(render){
   render(snapshot);
   channel?.addEventListener('message',({data})=>{
    if(data?.type!=='snapshot'||!data.snapshot)return;
    const incoming=data.snapshot;
    if(snapshot&&(incoming.startedAt<snapshot.startedAt||
      (incoming.startedAt===snapshot.startedAt&&
       (incoming.steps.length<snapshot.steps.length||(snapshot.status!=='RUNNING'&&incoming.status==='RUNNING')))))return;
    snapshot=incoming;
    try{sessionStorage.setItem(key,JSON.stringify(snapshot));}catch{}
    render(snapshot);
   });
   channel?.postMessage({type:'request'});
  }
 };
})();
