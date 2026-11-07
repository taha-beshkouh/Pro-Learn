import { useEffect, useRef, useState } from 'react'
import { roadmapSteps } from './homeData'

const roadmapPathSegments = [
  'vertical-start',
  'horizontal-first',
  'vertical-middle',
  'horizontal-second',
  'vertical-end',
  'horizontal-end',
] as const

function RoadmapPathSegments() {
  return roadmapPathSegments.map((segment) => (
    <span
      className={`roadmap-path__segment roadmap-path__segment--${segment}`}
      key={segment}
    />
  ))
}

export function HowItWorksSection() {
  const roadmapFrameRef = useRef<HTMLDivElement>(null)
  const [currentIndex, setCurrentIndex] = useState(-1)

  useEffect(() => {
    const roadmapFrame = roadmapFrameRef.current

    if (!roadmapFrame) {
      return
    }

    const reducedMotionQuery =
      typeof window.matchMedia === 'function'
        ? window.matchMedia('(prefers-reduced-motion: reduce)')
        : null
    const baseSegments = Array.from(
      roadmapFrame.querySelectorAll<HTMLElement>(
        '.roadmap-path__layer--base .roadmap-path__segment',
      ),
    )
    const activeSegments = Array.from(
      roadmapFrame.querySelectorAll<HTMLElement>(
        '.roadmap-path__layer--active .roadmap-path__segment',
      ),
    )
    let animationFrameId: number | null = null

    const updateProgress = () => {
      animationFrameId = null

      if (reducedMotionQuery?.matches) {
        activeSegments.forEach((segment) =>
          segment.style.setProperty('--segment-progress', '100%'),
        )
        return
      }

      const bounds = roadmapFrame.getBoundingClientRect()
      const firstSegment = baseSegments[0]?.getBoundingClientRect()
      if (!firstSegment) {
        return
      }

      const segmentLengths = baseSegments.map((segment) => {
        const segmentBounds = segment.getBoundingClientRect()
        return segment.classList.contains('roadmap-path__segment--horizontal-first') ||
          segment.classList.contains('roadmap-path__segment--horizontal-second') ||
          segment.classList.contains('roadmap-path__segment--horizontal-end')
          ? segmentBounds.width
          : segmentBounds.height
      })
      const pathLength = segmentLengths.reduce((sum, length) => sum + length, 0)
      const pathStart = firstSegment.top - bounds.top
      const viewportCenter = window.innerHeight / 2
      const progress = Math.min(
        1,
        Math.max(
          0,
          (viewportCenter - bounds.top - pathStart) /
            Math.max(bounds.height - pathStart, 1),
        ),
      )
      let distanceRemaining = progress * pathLength

      activeSegments.forEach((segment, index) => {
        const length = segmentLengths[index] ?? 0
        const segmentProgress =
          length > 0 ? Math.min(1, Math.max(0, distanceRemaining / length)) : 0
        segment.style.setProperty('--segment-progress', `${segmentProgress * 100}%`)
        distanceRemaining -= length
      })
    }

    const queueProgressUpdate = () => {
      if (animationFrameId !== null) {
        return
      }

      if (typeof window.requestAnimationFrame === 'function') {
        animationFrameId = window.requestAnimationFrame(updateProgress)
      } else {
        updateProgress()
      }
    }

    const stepElements = Array.from(
      roadmapFrame.querySelectorAll<HTMLElement>('.roadmap-list__step'),
    )
    let stepObserver: IntersectionObserver | null = null

    if (typeof IntersectionObserver === 'function') {
      stepObserver = new IntersectionObserver(
        (entries) => {
          const highestVisibleIndex = Math.max(
            -1,
            ...entries
              .filter((entry) => entry.isIntersecting)
              .map((entry) => stepElements.indexOf(entry.target as HTMLElement)),
          )
          if (highestVisibleIndex >= 0) {
            setCurrentIndex(highestVisibleIndex)
          }
        },
        {
          rootMargin: '-42% 0px -42% 0px',
          threshold: 0,
        },
      )
      stepElements.forEach((step) => stepObserver?.observe(step))
    }

    queueProgressUpdate()
    window.addEventListener('scroll', queueProgressUpdate, { passive: true })
    window.addEventListener('resize', queueProgressUpdate)
    reducedMotionQuery?.addEventListener('change', queueProgressUpdate)

    return () => {
      if (animationFrameId !== null) {
        window.cancelAnimationFrame(animationFrameId)
      }
      stepObserver?.disconnect()
      window.removeEventListener('scroll', queueProgressUpdate)
      window.removeEventListener('resize', queueProgressUpdate)
      reducedMotionQuery?.removeEventListener('change', queueProgressUpdate)
    }
  }, [])

  return (
    <section
      className="home-roadmap"
      id="how-it-works"
      aria-labelledby="roadmap-title"
    >
      <h2 id="roadmap-title">نقشه راه پلتفرم</h2>

      <div className="roadmap-frame" ref={roadmapFrameRef}>
        <div className="roadmap-path" aria-hidden="true">
          <div className="roadmap-path__layer roadmap-path__layer--base">
            <RoadmapPathSegments />
          </div>
          <div className="roadmap-path__layer roadmap-path__layer--active">
            <RoadmapPathSegments />
          </div>
        </div>

        <ol className="roadmap-list">
          {roadmapSteps.map((step, index) => (
            <li
              className={`roadmap-list__step${index === currentIndex ? ' is-current' : ''}`}
              key={step.title}
            >
              <div className="roadmap-list__copy">
                <h3>{step.title}</h3>
                <p>{step.description}</p>
              </div>
              <img src={step.image} alt="" aria-hidden="true" />
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}
