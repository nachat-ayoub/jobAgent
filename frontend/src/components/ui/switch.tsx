import type { ComponentProps, MouseEvent } from "react"
import { cn } from "@/lib/utils"

type Props = Omit<ComponentProps<"button">, "type" | "role" | "aria-checked" | "onClick"> & {
  checked: boolean
  onCheckedChange: (checked: boolean, event: MouseEvent<HTMLButtonElement>) => void
}

/** Local shadcn-style switch, backed by an accessible native button. */
export function Switch({ checked, onCheckedChange, className, ...props }: Props) {
  return <button {...props} type="button" role="switch" aria-checked={checked}
    data-slot="switch" data-state={checked ? "checked" : "unchecked"}
    onClick={event => onCheckedChange(!checked, event)}
    className={cn("inline-flex shrink-0 h-5 w-9 items-center rounded-full border border-input bg-muted p-0.5 disabled:opacity-50 disabled:cursor-not-allowed data-[state=checked]:bg-primary data-[state=checked]:border-primary", className)}>
    <span aria-hidden="true" className={cn("size-3.5 rounded-full bg-muted-foreground pointer-events-none", checked && "translate-x-3.5 bg-primary-foreground")}/>
  </button>
}
