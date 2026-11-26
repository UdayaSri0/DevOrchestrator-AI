import {useEffect,useState} from 'react'

export type WorkflowEvent={id:number;workflow_id:string;kind:string;detail:string;created_at:string;agent_id?:string|null;execution_id?:string|null}

/** Bearer-authenticated SSE with persisted replay and event-id de-duplication. */
export function useWorkflowStream(workflowId:string|null,token:string){
 const [events,setEvents]=useState<WorkflowEvent[]>([])
 const [connection,setConnection]=useState<'idle'|'connecting'|'live'|'reconnecting'>('idle')
 useEffect(()=>{
  if(!workflowId||!token){setEvents([]);setConnection('idle');return}
  const controller=new AbortController()
  let after=0
  let stopped=false
  let timer:ReturnType<typeof setTimeout>|undefined
  const add=(event:WorkflowEvent)=>{if(!Number.isSafeInteger(event.id)||event.id<=0)return;after=Math.max(after,event.id);setEvents(previous=>previous.some(item=>item.id===event.id)?previous:[...previous,event].sort((a,b)=>a.id-b.id))}
  async function run(){
   while(!stopped){
    try{
     setConnection(after?'reconnecting':'connecting')
     const response=await fetch(`/api/workflows/${workflowId}/stream?after=${after}`,{headers:{Authorization:`Bearer ${token}`},signal:controller.signal})
     if(!response.ok||!response.body)throw new Error(`Stream HTTP ${response.status}`)
     setConnection('live')
     const reader=response.body.getReader();const decoder=new TextDecoder();let buffer=''
     while(!stopped){
      const {done,value}=await reader.read();if(done)break
      buffer+=decoder.decode(value,{stream:true}).replace(/\r\n/g,'\n')
      let boundary=buffer.indexOf('\n\n')
      while(boundary>=0){
       const frame=buffer.slice(0,boundary);buffer=buffer.slice(boundary+2)
       const data=frame.split('\n').filter(line=>line.startsWith('data:')).map(line=>line.slice(5).trimStart()).join('\n')
       if(data){try{add(JSON.parse(data) as WorkflowEvent)}catch{/* Ignore malformed frames; reconnect fetches persisted events. */}}
       boundary=buffer.indexOf('\n\n')
      }
     }
    }catch{if(stopped)break}
    if(stopped)break
    setConnection('reconnecting')
    await new Promise<void>(resolve=>{timer=setTimeout(resolve,1500)})
   }
  }
  void run()
  return()=>{stopped=true;controller.abort();if(timer)clearTimeout(timer)}
 },[workflowId,token])
 return {events,connection}
}
