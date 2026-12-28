/** Fixed public source domains only. Never forward a job URL, search, company
 * name, account, key or private profile field to the favicon service. */
export const sourceDomains = {
  himalayas:"himalayas.app", stagiaires:"stagiaires.ma",
  inetum:"inetum.com", alten:"alten.com", nuitee:"nuitee.com",
  scaleway:"scaleway.com", devoteam:"devoteam.com", sqli:"sqli.com",
  coface:"coface.com", scalian:"scalian.com", trigo:"trigo-group.com",
  talan:"talan.com", digitalvirgo:"digitalvirgo.com", wavestone:"wavestone.com",
  theodo:"theodo.com", screeningpass:"screeningpass.ai", arbeitnow:"arbeitnow.com",
  jobicy:"jobicy.com", remotive:"remotive.com", forvismazars:"forvismazars.com",
  jooble:"ma.jooble.org", tavily:"tavily.com", linkedin:"linkedin.com",
  indeed:"indeed.com", zip_recruiter:"ziprecruiter.com", glassdoor:"glassdoor.com",
  google:"google.com", bayt:"bayt.com", naukri:"naukri.com",
  bdjobs:"bdjobs.com", hellowork:"hellowork.com", seek:"seek.com.au", wellfound:"wellfound.com",
  "linkedin-manual":"linkedin.com", "indeed-manual":"indeed.com",
} as const

export function sourceFavicon(source?: string): string | undefined {
  if (!source || !Object.hasOwn(sourceDomains, source)) return undefined
  const domain = sourceDomains[source as keyof typeof sourceDomains]
  return "https://www.google.com/s2/favicons?domain="+encodeURIComponent(domain)+"&sz=64"
}
