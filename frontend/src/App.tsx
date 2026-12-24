import { version } from "../package.json"
import { Button } from "@/components/ui/button"
import { themePresets, useThemePreset } from "@/lib/theme-presets"
import { BrandLockup } from "@/components/BrandLockup"
import { useEffect, useLayoutEffect, useRef, useState } from "react"
import { Link, NavLink, useLocation } from "react-router-dom"
import { ChevronRight, PanelLeft, Moon, Sun, Laptop, Server, Menu, X } from "lucide-react"
import { modules } from "@/lib/modules"
import { useWorkspace } from "@/lib/workspace"
import { LiveNotices } from "@/components/LiveNotices"
import { WorkspaceRoutes } from "@/components/WorkspaceRoutes"

export default function App() {
  const {pathname, search} = useLocation()
  const page = modules.find(item => item.path === pathname) ?? (/^\/jobs\/[^/]+$/.test(pathname)
    ? {...modules[1], title:"Job details"} : /^\/applications\/\d+$/.test(pathname) ? {...modules[2], title:"Application details"} : undefined)
  const {health,journal,notices,dismiss} = useWorkspace(pathname === "/")
  const [collapsed,setCollapsed] = useState(() => localStorage.getItem("sidebar") === "collapsed")
  useEffect(() => { localStorage.setItem("sidebar", collapsed ? "collapsed" : "expanded") }, [collapsed])
  const [mobile,setMobile] = useState(false)
  const menu = useRef<HTMLButtonElement>(null)
  const sidebar = useRef<HTMLElement>(null)
  useEffect(() => {
    if (!mobile) return
    sidebar.current?.querySelector<HTMLElement>("a")?.focus()
    function keydown(event: KeyboardEvent) {
      if (event.key === "Tab") {
        const links = sidebar.current?.querySelectorAll<HTMLAnchorElement>("a")
        const first = links?.[0]
        const last = links?.[links.length - 1]
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault()
          menu.current?.focus()
        } else if (event.shiftKey && document.activeElement === menu.current) {
          event.preventDefault()
          last?.focus()
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault()
          menu.current?.focus()
        } else if (!event.shiftKey && document.activeElement === menu.current) {
          event.preventDefault()
          first?.focus()
        }
      }
      if (event.key === "Escape") {
        setMobile(false)
        menu.current?.focus()
      }
    }
    window.addEventListener("keydown", keydown)
    return () => window.removeEventListener("keydown", keydown)
  }, [mobile])
  const [preset,setPreset] = useThemePreset()
  const [dark,setDark] = useState(() => (localStorage.getItem("theme") ?? (window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light")) === "dark")
  useLayoutEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light"
    localStorage.setItem("theme", dark ? "dark" : "light")
  }, [dark])
  useLayoutEffect(() => {
    const palette = themePresets.find(item => item.id === preset) ?? themePresets[0]
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", palette[dark ? "dark" : "light"].background)
  }, [preset, dark])
  useEffect(() => { document.title = (page?.title ?? "Page unavailable") + " · JobAgent" }, [page?.title])
  const connected = health.isSuccess && health.data.status === "ready"
  const status = connected ? "Backend connected" : health.isPending ? "Checking connection" : "Backend unavailable"
  return <div className={'shell '+(collapsed ? 'compact ' : '')+(mobile ? 'open' : '')}>
    <a className="skip" href="#main">Skip navigation</a>
    <LiveNotices notices={notices} dismiss={dismiss} />
    {mobile && <button className="overlay" tabIndex={-1} aria-label="Close navigation" onClick={() => {setMobile(false); menu.current?.focus()}}/>}
    <aside ref={sidebar} id="workspace-navigation" className="workspace-sidebar">
      <Link to="/" className="brand" aria-label="JobAgent overview" onClick={() => setMobile(false)}>
        <BrandLockup/>
      </Link>
      <nav aria-label="Main navigation">{["Workspace","Communications","System"].map(group =>
        <section key={group}><h2>{group}</h2>{modules.filter(m => m.group === group).map(m =>
          <NavLink key={m.path} to={m.path} end={m.path === "/"} title={m.title} aria-label={m.title}
            className={({isActive}) => isActive || (m.path === "/discovery" && pathname.startsWith("/jobs/")) ? "active" : ""}
            onClick={() => setMobile(false)}><m.icon size={17} aria-hidden="true"/><span>{m.title}</span></NavLink>)}</section>)}</nav>
      <div className="local"><span className="local-icon"><Laptop size={17} aria-hidden="true"/></span>
        <div><b>Local workspace</b><small>Data stays on this device</small></div></div>
    </aside>
    <div className="body">
      <header className="bar">
        <Button variant="ghost" size="icon" className="desktop" aria-label="Toggle sidebar" aria-expanded={!collapsed} onClick={() => setCollapsed(!collapsed)}><PanelLeft size={18}/></Button>
        <Button variant="ghost" size="icon" ref={menu} className="mobile" aria-controls="workspace-navigation" aria-label="Toggle navigation" aria-expanded={mobile} onClick={() => setMobile(!mobile)}>{mobile ? <X/> : <Menu/>}</Button>
        <div className="breadcrumb"><span>{page?.group ?? "Workspace"}</span><ChevronRight size={14} aria-hidden="true"/><strong>{page?.title ?? "Page unavailable"}</strong></div>
        <div className="bar-actions"><span role="status" className={'connection '+(connected?'online':'')}><i/>{status}</span>
          <Button variant="ghost" size="icon" className="theme" disabled={mobile} onClick={() => setDark(!dark)} aria-label={'Use '+(dark?'light':'dark')+' theme'}>{dark ? <Sun size={18}/> : <Moon size={18}/>}</Button></div>
      </header>
      <main id="main" tabIndex={-1} inert={mobile} className="page-content">
        {pathname !== "/" && !/^\/jobs\/\d+$/.test(pathname) && <div className="heading"><div><h1>{page?.title ?? "Page unavailable"}</h1><p>{page?.detail ?? "This workspace route could not be found."}</p></div></div>}
        <WorkspaceRoutes pathname={pathname} search={search} page={page}
          dashboard={{entries:journal.data ?? [], loading:journal.isPending, error:journal.isError, connected}}
          appearance={{preset, onPresetChange:setPreset, dark, onDarkChange:setDark}}/>
    <footer><Server size={14}/> Local workspace <span><Link to="/settings#settings-updates" title="Check for JobAgent updates">JobAgent · v{version}</Link></span></footer></main></div>
  </div>
}
