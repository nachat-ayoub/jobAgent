import { profileRequest } from "./profile"

export type Policy = {
  mode:"manual"|"assisted"|"autonomous"; timezone:string; presets:number[]; cross_location_fallback?:boolean
  minimum_score:number; max_age:number; analysis_limit:number; daily_packages:number
  language:string; template:string; intervals:Record<string,number>; enabled_tasks:string[]
}
export type AgentData = {
  state:string; policy:Policy; presets:{id:number;name:string}[]
  schedules:{task:string;due:number|null;success:number|null;retries:number}[]
  history:{id:number;task:string;status:string;step:string;detail:string;dry:boolean;started:number;counts:Record<string,number>}[]
  review:{mail:number;calendar:number}; suggestions:{id:number;title:string;score:number}[]
  totals:Record<string,number>; pending:number; integrations:Record<string,string>
}
export async function agentStatus(): Promise<AgentData> {
  return (await profileRequest("/agent")).json()
}
