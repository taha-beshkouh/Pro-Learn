import { act, fireEvent, render } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { HowItWorksSection } from './HowItWorksSection'

const segmentDimensions = [
  { name: 'vertical-start', top: 135, width: 2, height: 100 },
  { name: 'horizontal-first', top: 235, width: 400, height: 2 },
  { name: 'vertical-middle', top: 235, width: 2, height: 500 },
  { name: 'horizontal-second', top: 735, width: 500, height: 2 },
  { name: 'vertical-end', top: 735, width: 2, height: 300 },
  { name: 'horizontal-end', top: 935, width: 200, height: 2 },
] as const

function rect(top: number, width: number, height: number): DOMRect {
  return {
    x: 0,
    y: top,
    top,
    right: width,
    bottom: top + height,
    left: 0,
    width,
    height,
    toJSON: () => ({}),
  } as DOMRect
}

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe('roadmap scroll progress', () => {
  it('keeps images visually neutral while current-step text detection changes', () => {
    let onIntersection: IntersectionObserverCallback | undefined
    let observer: IntersectionObserver | undefined
    vi.stubGlobal(
      'IntersectionObserver',
      class {
        constructor(callback: IntersectionObserverCallback) {
          onIntersection = callback
          observer = this as unknown as IntersectionObserver
        }

        observe() {}
        disconnect() {}
      },
    )

    const { container } = render(<HowItWorksSection />)
    const steps = Array.from(container.querySelectorAll<HTMLElement>('.roadmap-list__step'))
    const images = steps.map((step) => step.querySelector('img') as HTMLImageElement)
    const initialImageMarkup = images.map((image) => image.outerHTML)
    const isCurrent = (index: number) =>
      steps[index].classList.contains('is-current')
    const expectNeutralImages = () => {
      expect(images.map((image) => image.outerHTML)).toEqual(initialImageMarkup)
    }
    const notify = (index: number, isIntersecting: boolean) => {
      act(() => {
        onIntersection?.(
          [
            {
              target: steps[index],
              isIntersecting,
            } as unknown as IntersectionObserverEntry,
          ],
          observer as IntersectionObserver,
        )
      })
    }

    expect(steps).toHaveLength(4)
    expect(steps.every((step) => !step.classList.contains('is-current'))).toBe(true)
    expectNeutralImages()

    notify(1, true)
    expect(steps.map((step) => step.classList.contains('is-current'))).toEqual([
      false,
      true,
      false,
      false,
    ])
    expect(isCurrent(1)).toBe(true)
    expectNeutralImages()

    notify(1, false)
    expect(steps[1].classList.contains('is-current')).toBe(true)
    notify(3, true)
    expect(steps.map((step) => step.classList.contains('is-current'))).toEqual([
      false,
      false,
      false,
      true,
    ])
    expect(isCurrent(1)).toBe(false)
    expect(isCurrent(3)).toBe(true)
    notify(3, false)
    expect(steps[3].classList.contains('is-current')).toBe(true)
    expectNeutralImages()
    notify(0, true)
    expect(steps.map((step) => step.classList.contains('is-current'))).toEqual([
      true,
      false,
      false,
      false,
    ])
    expectNeutralImages()
  })

  it('fills horizontal segments proportionally and reverses smoothly on scroll', () => {
    let frameTop = 500
    let firstHorizontalWidth = 400
    vi.stubGlobal('innerHeight', 1000)
    vi.stubGlobal('requestAnimationFrame', undefined)
    vi.spyOn(Element.prototype, 'getBoundingClientRect').mockImplementation(
      function (this: Element) {
        if (this.classList.contains('roadmap-frame')) {
          return rect(frameTop, 1000, 1000)
        }

        const segment = segmentDimensions.find(({ name }) =>
          this.classList.contains(`roadmap-path__segment--${name}`),
        )
        if (segment) {
          return rect(
            frameTop + segment.top,
            segment.name === 'horizontal-first'
              ? firstHorizontalWidth
              : segment.width,
            segment.height,
          )
        }
        return rect(0, 0, 0)
      },
    )

    const { container } = render(<HowItWorksSection />)
    const activeSegments = Array.from(
      container.querySelectorAll<HTMLElement>(
        '.roadmap-path__layer--active .roadmap-path__segment',
      ),
    )
    const progress = (index: number) =>
      Number.parseFloat(activeSegments[index].style.getPropertyValue('--segment-progress'))

    expect(activeSegments).toHaveLength(6)
    expect(activeSegments.every((_, index) => progress(index) === 0)).toBe(true)

    frameTop = 269.85
    fireEvent.scroll(window)
    expect(progress(0)).toBe(100)
    expect(progress(1)).toBeCloseTo(30, 4)
    expect(progress(2)).toBe(0)

    firstHorizontalWidth = 800
    fireEvent.resize(window)
    expect(progress(1)).toBeCloseTo(20.5, 4)

    frameTop = 330
    fireEvent.scroll(window)
    expect(progress(0)).toBeGreaterThan(0)
    expect(progress(0)).toBeLessThan(100)
    expect(progress(1)).toBe(0)

    firstHorizontalWidth = 400
    frameTop = -132.375
    fireEvent.resize(window)
    expect(progress(2)).toBe(100)
    expect(progress(3)).toBeCloseTo(30, 4)
    expect(progress(4)).toBe(0)

    frameTop = -439.45
    fireEvent.scroll(window)
    expect(progress(4)).toBe(100)
    expect(progress(5)).toBeCloseTo(30, 4)

    frameTop = -500
    fireEvent.scroll(window)
    expect(activeSegments.every((_, index) => progress(index) === 100)).toBe(true)
  })
})
