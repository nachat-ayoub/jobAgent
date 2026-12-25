import type { Filters } from "@/lib/discovery"

export type SearchTemplate = {
  id: string
  title: string
  location: "Morocco" | "Worldwide remote"
  kind: "internship" | "junior_fulltime" | "fulltime"
  keywords: readonly string[]
}

/** Small bilingual search starting points, never automatically run or saved. */
export const searchTemplates: readonly SearchTemplate[] = [
  { id: "morocco-backend", title: "Backend internship", location: "Morocco", kind: "internship",
    keywords: ["Stage développeur backend", "Backend Developer Intern"] },
  { id: "morocco-fullstack", title: "Full-stack internship", location: "Morocco", kind: "internship",
    keywords: ["Stage développeur full stack", "Full Stack Developer Intern"] },
  { id: "morocco-frontend", title: "Frontend internship", location: "Morocco", kind: "internship",
    keywords: ["Stage développement frontend", "Frontend Development Internship"] },
  { id: "morocco-software", title: "Software engineering internship", location: "Morocco", kind: "internship",
    keywords: ["Stage PFE informatique", "Software Engineer Intern"] },
  { id: "worldwide-internship", title: "Remote technology internship", location: "Worldwide remote", kind: "internship",
    keywords: ["Stage développeur backend", "Backend Developer Intern", "Stage développement logiciel", "Software Engineering Internship"] },
  { id: "morocco-junior", title: "Junior software roles", location: "Morocco", kind: "junior_fulltime",
    keywords: ["Développeur backend junior", "Junior Backend Developer", "Développeur full stack junior", "Junior Software Engineer"] },
  { id: "worldwide-junior", title: "Remote junior software roles", location: "Worldwide remote", kind: "junior_fulltime",
    keywords: ["Développeur logiciel junior", "Junior Software Engineer", "Développeur backend junior", "Junior Backend Developer"] },
  { id: "morocco-fulltime", title: "Software roles · all seniorities", location: "Morocco", kind: "fulltime",
    keywords: ["Développeur backend", "Backend Developer", "Développeur full stack", "Software Engineer"] },
  { id: "worldwide-fulltime", title: "Remote software roles · all seniorities", location: "Worldwide remote", kind: "fulltime",
    keywords: ["Backend Developer", "Software Engineer", "Full Stack Developer"] },
]

/** Apply only on user request. Preserve existing sources and other chosen limits. */
export function applySearchTemplate(current: Filters, template: SearchTemplate): Filters {
  return {
    ...current,
    keyword: template.keywords[0],
    keywords: [...template.keywords],
    location: template.location,
    locations: [template.location],
    kind: template.kind,
    ...(template.kind === "internship" ? { minimum_months: Math.max(current.minimum_months ?? 0, 4) } : {}),
  }
}

/** Match backend's ordinary French/English case, whitespace and accent folding.
 * Retain the first original spelling for the provider query.
 */
export function uniqueQueryLines(value: string): string[] {
  const lines = new Map<string, string>()
  for (const raw of value.split("\n")) {
    const line = raw.trim()
    const key = line.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase().replace(/\s+/g, " ")
    if (key && !lines.has(key)) lines.set(key, line)
  }
  return [...lines.values()]
}
