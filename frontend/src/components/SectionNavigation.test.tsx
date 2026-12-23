import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import { afterEach, expect, it, vi } from "vitest"
import { activeSection, SectionNavigation } from "./SectionNavigation"

afterEach(() => { cleanup(); vi.restoreAllMocks() })

const sections = [["one","One"],["two","Two"],["three","Three"]] as const

it("tracks reached sections, preserves a chosen same-row sibling, and reaches a short final section", () => {
  const bounds = [{id:"one",top:-200,bottom:200},{id:"two",top:200,bottom:600},{id:"three",top:600,bottom:750}]
  expect(activeSection(bounds, 68, 800, false)).toBe("one")
  expect(activeSection(bounds, 208, 800, false)).toBe("two")
  expect(activeSection(bounds, 68, 800, true)).toBe("three")
  expect(activeSection([{id:"one",top:-50,bottom:80},{id:"two",top:-50,bottom:600}], 68, 800, false, "two")).toBe("two")
  expect(activeSection([{id:"one",top:-50,bottom:50},{id:"two",top:-50,bottom:600}], 68, 800, false, "one")).toBe("two")
})

it("sets one accessible location on scroll without changing the URL and supports deep links", async () => {
  let offset = 0
  const scroll = vi.fn()
  const originalY = Object.getOwnPropertyDescriptor(window, "scrollY")
  Object.defineProperty(window, "scrollY", {configurable:true, get:()=>offset})
  Object.defineProperty(HTMLElement.prototype, "scrollIntoView", {configurable:true, value:scroll})
  try {
    render(<MemoryRouter initialEntries={["/settings#two"]}><SectionNavigation sections={sections} label="Sections" className="settings-nav"/>
      {sections.map(([id], index) => <section key={id} id={id} tabIndex={-1} ref={element => {
        if (element) element.getBoundingClientRect = () => ({top:index*500+180-offset,bottom:(index+1)*500+180-offset} as DOMRect)
      }}/>)}</MemoryRouter>)
    expect(screen.getByRole("link",{name:"Two"}).getAttribute("aria-current")).toBe("location")
    expect(document.activeElement?.id).toBe("two")
    expect(scroll).toHaveBeenCalled()
    offset = 700
    fireEvent.scroll(window)
    await waitFor(() => expect(screen.getByRole("link",{name:"Two"}).getAttribute("aria-current")).toBe("location"))
    offset = 1250
    fireEvent.scroll(window)
    await waitFor(() => expect(screen.getByRole("link",{name:"Three"}).getAttribute("aria-current")).toBe("location"))
    expect(screen.getByRole("navigation",{name:"Sections"}).querySelectorAll('[aria-current="location"]')).toHaveLength(1)
    fireEvent.click(screen.getByRole("link",{name:"One"}))
    expect(document.activeElement?.id).toBe("one")
    expect(scroll).toHaveBeenCalledTimes(2)
  } finally {
    Reflect.deleteProperty(HTMLElement.prototype,"scrollIntoView")
    if (originalY) Object.defineProperty(window,"scrollY",originalY)
  }
})
