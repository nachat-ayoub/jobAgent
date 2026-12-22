import { cleanup, render, screen } from "@testing-library/react"
import { afterEach, expect, it } from "vitest"
import { BrandLockup } from "./BrandLockup"
import { AGENT, JOB, MATCH, MONOGRAM } from "@/assets/brand/geometry"

afterEach(cleanup)

it("renders the distinct brand geometry without an additional accessible link name or external asset", () => {
  const { container } = render(<a href="/" aria-label="JobAgent overview"><BrandLockup/></a>)
  expect(screen.getByRole("link", {name: "JobAgent overview"})).toBeTruthy()
  expect(container.querySelector(".brand-lockup")?.getAttribute("aria-hidden")).toBe("true")
  expect([...container.querySelectorAll(".brand-mark path")].map(path => path.getAttribute("d"))).toEqual([MONOGRAM, MATCH])
  expect([...container.querySelectorAll(".brand-wordmark path")].map(path => path.getAttribute("d"))).toEqual([...JOB, ...AGENT])
  expect(container.querySelector(".brand-copy")).toBeTruthy()
  expect(container.querySelector("img, svg image, svg text, svg use")).toBeNull()
})

it("uses semantic theme tokens rather than hard-coded palette colors", () => {
  const { container } = render(<BrandLockup/>)
  const [monogram, match] = container.querySelectorAll(".brand-mark path")
  expect(monogram.getAttribute("fill")).toBe("var(--brand-primary)")
  expect(match.getAttribute("stroke")).toBe("var(--brand-match)")
  expect(container.querySelector(".brand-wordmark g[stroke]")?.getAttribute("stroke")).toBe("currentColor")
  expect(container.querySelector(".brand-wordmark g[stroke='var(--brand-wordmark)']")).toBeTruthy()
})
