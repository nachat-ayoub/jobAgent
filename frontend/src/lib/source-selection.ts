export const sourceSelectionKey = "jobagent-discovery-selected-sources-v1"

type SourceCatalog = Record<string, string>

/** Keep only unique, currently recognized IDs, independent of provider mode. */
export function knownSources(ids: string[], catalog: SourceCatalog) {
  return [...new Set(ids.filter(id => Object.prototype.hasOwnProperty.call(catalog, id)))]
}

export function readSourceSelection(defaults: string[], catalog: SourceCatalog): string[] {
  try {
    const raw = localStorage.getItem(sourceSelectionKey)
    if (raw !== null) {
      const parsed: unknown = JSON.parse(raw)
      if (Array.isArray(parsed) && parsed.every(id => typeof id === "string"))
        return knownSources(parsed, catalog)
    }
  } catch {
    // Missing/blocked storage must not prevent a manual search.
  }
  return knownSources(defaults, catalog)
}

/** Only source IDs are saved, never profile fields or search configurations. */
export function saveSourceSelection(ids: string[], catalog: SourceCatalog) {
  const valid = knownSources(ids, catalog)
  try {
    localStorage.setItem(sourceSelectionKey, JSON.stringify(valid))
  } catch {
    // The current form still works when persistence is unavailable.
  }
  return valid
}

/** Stable catalog order inside the two groups; DOM order also matches reading/tab order. */
export function orderedSourceEntries(catalog: SourceCatalog, selected: string[]) {
  const entries = Object.entries(catalog)
  const chosen = new Set(selected)
  return [...entries.filter(([id]) => chosen.has(id)), ...entries.filter(([id]) => !chosen.has(id))]
}
