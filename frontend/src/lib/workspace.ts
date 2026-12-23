import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useLiveUpdates } from "./live-updates"

export type Entry = { id: number, message: string, created_at: string }
export type Health = { status: "ready", database: "connected", revision: string }

export async function read<T>(path: string): Promise<T> {
  const response = await fetch("/api/" + path, {signal: AbortSignal.timeout(5000)})
  if (!response.ok) throw new Error("Workspace service unavailable")
  return response.json()
}

export function useWorkspace(showJournal:boolean) {
  const client = useQueryClient()
  const health = useQuery({queryKey:["health"], queryFn:() => read<Health>("health"), refetchInterval:15000, retry:1})
  const journal = useQuery({queryKey:["activity","recent"], queryFn:() => read<Entry[]>("activity?limit=4"), refetchInterval:60000, enabled:showJournal})
  const live = useLiveUpdates(client)
  return {health, journal, ...live}
}
