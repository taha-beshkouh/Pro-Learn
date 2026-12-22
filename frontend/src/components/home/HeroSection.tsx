import { Link } from 'react-router-dom'
import { CharacterPeep } from './CharacterPeep'

export function HeroSection() {
  return (
    <section className="home-hero" aria-labelledby="home-title">
      <div className="home-hero__stage">
        <CharacterPeep
          character="shrug"
          showChip
          heroBubble
          className="home-hero__peep home-hero__peep--shrug"
        />
        <div className="home-hero__mark">
          <div className="home-hero__mark-row">
            <div className="home-hero__empty" aria-hidden="true" />
            <div className="home-hero__you">
              <p>IT'S YOU</p>
              <svg
                className="home-hero__arrow"
                viewBox="0 0 90 54"
                aria-hidden="true"
              >
                <path
                  d="M78 10C46 12 30 30 16 44"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.6"
                />
                <path
                  d="M16 44l10-1.5-3 8"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.6"
                  strokeLinejoin="round"
                />
              </svg>
            </div>
          </div>
          <span className="home-character__chip">some text</span>
        </div>
        <CharacterPeep
          character="bangs"
          showChip
          heroBubble
          className="home-hero__peep home-hero__peep--bangs"
        />
        <CharacterPeep
          character="sunglasses"
          showChip
          heroBubble
          className="home-hero__peep home-hero__peep--sun"
        />
      </div>
      <div className="home-hero__content">
        <h1 id="home-title">
          <span>کشف کن</span>
          <span>متصل شو</span>
          <span>خلق کن</span>
        </h1>
        <p className="home-hero__lead">
          مسیر تبدیل مهارت به تجربه واقعی از اینجا شروع می‌شود
        </p>
        <div className="home-actions">
          <Link className="home-button home-button--primary" to="/projects">
            <span className="home-button__label">دیدن پروژه‌ها</span>
          </Link>
          <a className="home-button home-button--ghost" href="#how-it-works">
            <span className="home-button__label">مسیر پلتفرم</span>
          </a>
        </div>
      </div>
    </section>
  )
}
