import { profileRequest } from "@/lib/profile"

type UpdateState = {
  state: "running" | "complete" | "failed"
  stage: string
  message: string
  backup?: string | null
  target?: string
  updated?: number
}
export type UpdateStatus = {
  version: string; available: boolean; running: boolean; current: string | null
  latest: string | null; latest_version?: string | null; reason: string | null; last: UpdateState | null
}
export const updateStatusKey = ["settings", "app-update"] as const
export const updateSummaryKey = ["settings", "app-update-summary"] as const

export async function updateRequest(path = "", body?: unknown) {
  return (await profileRequest("/settings/app-update"+path,body===undefined?{}:{
    method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)
  })).json()
}

