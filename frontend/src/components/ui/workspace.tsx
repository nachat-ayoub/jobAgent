import { Badge as ShadcnBadge } from "@/components/ui/badge"
import { Skeleton as ShadcnSkeleton } from "@/components/ui/skeleton"
import { Button } from "@/components/ui/button"
import type { ReactNode } from "react"
import { ChevronRight, type LucideIcon } from "lucide-react"

export function Badge({ children, tone = "neutral", dot = false }: {
  children: ReactNode; tone?: "neutral" | "success" | "warning" | "danger" | "info"; dot?: boolean
}) {
  return <ShadcnBadge variant="outline" className={`badge badge-${tone}`}>{dot && <span aria-hidden="true" />}{children}</ShadcnBadge>
}

export function SectionHeader({ title, description, action }: { title: string; description?: string; action?: ReactNode }) {
  return <header className="section-header"><div><h2>{title}</h2>{description && <p>{description}</p>}</div>{action}</header>
}

export function EmptyState({ icon: Icon, title, description, action }: {
  icon: LucideIcon; title: string; description?: string; action?: ReactNode
}) {
  return <div className="empty-state"><span className="icon-tile"><Icon size={20} aria-hidden="true" /></span>
    <div className="empty-state-copy"><h3>{title}</h3>{description && <p>{description}</p>}</div>{action && <div className="empty-state-action">{action}</div>}</div>
}

export function Skeleton({ label }: { label: string }) {
  return <div className="skeleton-state" role="status" aria-label={label}>
    <ShadcnSkeleton /><ShadcnSkeleton /><ShadcnSkeleton />
  </div>
}

export function CompanyMark({ name }: { name?: string }) {
  const initials = name?.trim().split(/[\s·-]+/).filter(Boolean).slice(0, 2).map(part => part[0]).join("").toUpperCase()
  return <span className="company-mark" aria-hidden="true">{initials || "?"}</span>
}

export function DisclosureLabel({ children }: { children: ReactNode }) {
  return <span className="disclosure-label"><ChevronRight size={16} aria-hidden="true" />{children}</span>
}

export function Toast({ children, dismiss }: { children: ReactNode; dismiss: () => void }) {
  return <div className="toast"><p role="status">{children}</p><Button size="icon-sm" variant="ghost" onClick={dismiss} aria-label="Dismiss notification">×</Button></div>
}
