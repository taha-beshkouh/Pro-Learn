import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { HeroSection } from './HeroSection'
import { RoleCardsSection } from './RoleCardsSection'

const homeCss = readFileSync(
  resolve(dirname(fileURLToPath(import.meta.url)), '../../styles/home.css'),
  'utf8',
)

vi.mock('../../auth/useAuth', () => ({
  useAuth: () => ({
    status: 'anonymous',
    error: null,
    refreshSession: vi.fn(),
  }),
}))

const FULLSTACK = "Yeah, I'm fullstack. I suffer on both ends btw I am 23"
const VIBES = '"Me pretending this roadmap isn\'t held together by vibes."'
const DESIGN =
  'My job is 10% design, 90% explaining why blue is not just blue.'

function renderHero() {
  const view = render(
    <MemoryRouter>
      <HeroSection />
    </MemoryRouter>,
  )
  const hero = view.container.querySelector('.home-hero')
  if (!(hero instanceof HTMLElement)) throw new Error('hero missing')
  return { ...view, hero }
}

function renderRoles() {
  return render(
    <MemoryRouter>
      <RoleCardsSection />
    </MemoryRouter>,
  )
}

function peep(root: ParentNode, id: string) {
  const node = root.querySelector(`[data-character="${id}"]`)
  if (!(node instanceof HTMLElement)) throw new Error(`missing ${id}`)
  return node
}

function artSrc(root: ParentNode, id: string) {
  return peep(root, id).querySelector('.home-character__art')?.getAttribute('src') ?? ''
}

function bubble(root: HTMLElement) {
  return root.querySelector('.home-character__bubble')
}

describe('homepage characters', () => {
  it('builds the IT\'S YOU hero from the three sent characters', () => {
    const { hero } = renderHero()

    const title = within(hero).getByRole('heading', { level: 1 })
    expect(title).toHaveTextContent('کشف کن')
    expect(title).toHaveTextContent('متصل شو')
    expect(title).toHaveTextContent('خلق کن')
    expect(within(hero).getByRole('link', { name: 'دیدن پروژه‌ها' })).toHaveAttribute('href', '/projects')
    expect(within(hero).getByRole('link', { name: 'مسیر پلتفرم' })).toHaveAttribute('href', '#how-it-works')
    expect(within(hero).getByText("IT'S YOU")).toBeInTheDocument()
    expect(within(hero).getAllByText('some text')).toHaveLength(1)
    expect(within(hero).getByText('full-stack developer')).toBeInTheDocument()
    expect(within(hero).getByText('product manager')).toBeInTheDocument()
    expect(within(hero).getByText('product designer')).toBeInTheDocument()
    expect(artSrc(hero, 'sunglasses')).toMatch(/peep-sunglasses\.svg/)
    expect(artSrc(hero, 'shrug')).toMatch(/peep-shrug\.svg/)
    expect(artSrc(hero, 'bangs')).toMatch(/peep-bangs\.svg/)
    expect(hero.querySelectorAll('[data-character]')).toHaveLength(3)
    expect(peep(hero, 'sunglasses')).toHaveAccessibleName(FULLSTACK)
    expect(peep(hero, 'shrug')).toHaveAccessibleName(VIBES)
    expect(peep(hero, 'bangs')).toHaveAccessibleName(DESIGN)
  })

  it('springs each character line in over 1200ms with the tail toward that character', () => {
    const { hero } = renderHero()
    const sunglasses = peep(hero, 'sunglasses')
    const shrug = peep(hero, 'shrug')
    const bangs = peep(hero, 'bangs')

    expect(bubble(sunglasses)).toBeNull()
    fireEvent.mouseEnter(sunglasses)
    const fullstack = bubble(sunglasses)
    if (!(fullstack instanceof HTMLElement)) throw new Error('fullstack bubble missing')
    expect(fullstack).toHaveClass('home-character__bubble--right')
    expect(fullstack).toHaveClass('home-character__bubble--hero')
    expect(fullstack).toHaveClass('home-character__bubble--hero-fullstack')
    expect(fullstack).toHaveTextContent(FULLSTACK)
    expect(fullstack.querySelectorAll('span')).toHaveLength(3)
    expect(fullstack.querySelector('strong')).toHaveTextContent('I am 23')
    expect(sunglasses).toHaveClass('is-speaking')
    expect(sunglasses).toHaveAttribute('data-spring-stiffness', '32')
    expect(sunglasses).toHaveAttribute('data-spring-damping', '10')
    expect(sunglasses).toHaveAttribute('data-spring-mass', '1')
    expect(sunglasses).toHaveAttribute('data-spring-ms', '1200')

    fireEvent.mouseLeave(sunglasses)
    expect(bubble(sunglasses)).toBeNull()

    fireEvent.mouseEnter(shrug)
    const vibes = bubble(shrug)
    if (!(vibes instanceof HTMLElement)) throw new Error('shrug bubble missing')
    expect(vibes).toHaveClass('home-character__bubble--left')
    expect(vibes).toHaveClass('home-character__bubble--hero')
    expect(vibes).toHaveTextContent(VIBES)

    fireEvent.mouseEnter(bangs)
    const design = bubble(bangs)
    if (!(design instanceof HTMLElement)) throw new Error('designer bubble missing')
    expect(design).toHaveClass('home-character__bubble--left')
    expect(design).toHaveClass('home-character__bubble--hero')
    expect(design).toHaveTextContent(DESIGN)
  })

  it('maps the three role cards to the sent characters and their lines', () => {
    renderRoles()
    const frontend = screen.getByRole('link', {
      name: 'Front-end developer - دیدن پروژه‌ها',
    })
    const product = screen.getByRole('link', {
      name: 'Product Designer - دیدن پروژه‌ها',
    })
    const backend = screen.getByRole('link', {
      name: 'Back-end developer - دیدن پروژه‌ها',
    })

    expect(artSrc(frontend, 'sunglasses')).toMatch(/peep-sunglasses\.svg/)
    expect(artSrc(product, 'shrug')).toMatch(/peep-shrug\.svg/)
    expect(artSrc(backend, 'bangs')).toMatch(/peep-bangs\.svg/)
    expect(frontend).toHaveAttribute('href', '/projects')
    expect(product).toHaveAttribute('href', '/projects')
    expect(backend).toHaveAttribute('href', '/projects')

    fireEvent.mouseEnter(frontend)
    expect(bubble(frontend)).toHaveClass('home-character__bubble--right')
    expect(bubble(frontend)).toHaveTextContent(FULLSTACK)
    fireEvent.mouseLeave(frontend)

    fireEvent.mouseEnter(product)
    expect(bubble(product)).toHaveClass('home-character__bubble--left')
    expect(bubble(product)).toHaveTextContent(VIBES)
    fireEvent.mouseLeave(product)

    fireEvent.mouseEnter(backend)
    expect(bubble(backend)).toHaveClass('home-character__bubble--left')
    expect(bubble(backend)).toHaveTextContent(DESIGN)
  })

  it('keeps the hover curve as the 1200ms custom spring, not a generic ease', () => {
    const rule = homeCss.match(
      /\.home-character\.is-speaking \.home-character__bubble \{[^}]+\}/,
    )
    expect(rule).not.toBeNull()
    expect(rule?.[0]).toContain('animation-duration: 1200ms')
    expect(rule?.[0]).toContain('animation-timing-function: linear')
    expect(rule?.[0]).not.toContain('ease')
    expect(homeCss).toContain('opacity: 0.1178')
    expect(homeCss).toContain('opacity: 0.5545')
    expect(homeCss).toContain('opacity: 0.9172')
    expect(homeCss).toContain('translate3d(-0.06px, 0, 0)')
    expect(homeCss).toContain('width: 250.4px')
    expect(homeCss).toContain('height: 169.6px')
    expect(homeCss).toContain('width: 200px')
    expect(homeCss).toContain('height: 270px')
    expect(homeCss).toContain('.home-character__bubble--right')
    expect(homeCss).toContain('.home-character__bubble--left')
  })

  it('lifts only hero character art with the supplied hover timing', () => {
    expect(homeCss).toMatch(/\.home-hero \.home-character__art \{[^}]*transition: transform 1212ms linear\(/)
    expect(homeCss).toMatch(/\.home-hero \.home-character\.is-speaking \.home-character__art \{[^}]*translateY\(-12px\)/)
    expect(homeCss).toMatch(/\.home-hero \.home-character\.is-speaking \.home-character__bubble \{[^}]*1212ms/)
    expect(homeCss).toContain('hero-speech-bubble.svg')
  })

  it('points the two right-side hero bubbles back toward their characters', () => {
    expect(homeCss).toMatch(/\.home-hero \.home-character__bubble--hero\.home-character__bubble--left \{[^}]*speech-bubble\.svg/)
    expect(homeCss).toMatch(/\.home-character__bubble--left \{[^}]*left: calc\(100% \+ 12px\)/)
    expect(homeCss).toMatch(/\.home-character__bubble--right \{[^}]*right: calc\(100% \+ 12px\)/)
  })

  it('places the designer on the lower left and keeps the labels against the art', () => {
    const { hero } = renderHero()
    expect(peep(hero, 'shrug')).toHaveClass('home-hero__peep--shrug')
    expect(peep(hero, 'bangs')).toHaveClass('home-hero__peep--bangs')
    expect(peep(hero, 'sunglasses')).toHaveClass('home-hero__peep--sun')
    expect(homeCss).toContain("'bangs sun'")
    expect(homeCss).toMatch(/\.home-hero \.home-character__chip \{[^}]*margin-top: 0/)
  })
})
