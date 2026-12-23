import { Button } from "@/components/ui/button"
import { searchTemplates, type SearchTemplate } from "@/lib/search-templates"
import { ArrowRight } from "lucide-react"

export function DiscoverySearchTemplates({ onApply, disabled, applied }: {
  onApply: (template: SearchTemplate) => void
  disabled: boolean
  applied: string
}) {
  return <details className="search-template-panel" open>
    <summary>Quick-start search templates</summary>
    <p>Apply a bilingual starting point to your current draft. This replaces keywords, location and contract; internship templates use at least 4 months. Your sources, skill, age, exact duration, unknown-duration option and match limit stay unchanged.</p>
    <div className="search-template-grid">
      {searchTemplates.map(template => <Button key={template.id} type="button" disabled={disabled}
        aria-label={`Apply ${template.title}, ${template.location}`}
        onClick={() => onApply(template)}
        className="search-template-option">
        <span><strong>{template.title}</strong>
          <small>{template.location} · {template.keywords.length} terms{template.kind === "junior_fulltime" ? " · Full-time" : ""}</small>
        </span><ArrowRight size={16} aria-hidden="true"/>
      </Button>)}
    </div>
    {applied && <p role="status">{applied} applied to the draft. Review the fields, then search or save as a configuration.</p>}
  </details>
}
