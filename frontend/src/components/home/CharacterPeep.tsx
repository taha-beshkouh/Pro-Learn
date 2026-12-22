import { useState } from 'react'
import {
  CHARACTER_SPRING,
  HOME_CHARACTERS,
  type HomeCharacterId,
} from './characterData'

export type { HomeCharacterId } from './characterData'

type Props = {
  character: HomeCharacterId
  className?: string
  showChip?: boolean
  speaking?: boolean
  embedded?: boolean
  heroBubble?: boolean
}

export function CharacterPeep({
  character,
  className,
  showChip = false,
  speaking,
  embedded = false,
  heroBubble = false,
}: Props) {
  const [hovered, setHovered] = useState(false)
  const meta = HOME_CHARACTERS[character]
  const open = speaking ?? hovered
  const controlled = speaking !== undefined

  return (
    <div
      className={[
        'home-character',
        `home-character--${character}`,
        open ? 'is-speaking' : '',
        className ?? '',
      ]
        .filter(Boolean)
        .join(' ')}
      data-character={character}
      data-spring-stiffness={CHARACTER_SPRING.stiffness}
      data-spring-damping={CHARACTER_SPRING.damping}
      data-spring-mass={CHARACTER_SPRING.mass}
      data-spring-ms={CHARACTER_SPRING.durationMs}
      role={embedded ? undefined : 'group'}
      aria-label={embedded ? undefined : meta.speech}
      onMouseEnter={controlled ? undefined : () => setHovered(true)}
      onMouseLeave={controlled ? undefined : () => setHovered(false)}
      onFocus={controlled ? undefined : () => setHovered(true)}
      onBlur={controlled ? undefined : () => setHovered(false)}
      tabIndex={embedded ? undefined : 0}
    >
      <span className="home-character__frame">
        <img className="home-character__art" src={meta.src} alt="" />
        {open ? (
          <p
            className={`home-character__bubble home-character__bubble--${meta.tail}${heroBubble ? ' home-character__bubble--hero' : ''}${heroBubble && character === 'sunglasses' ? ' home-character__bubble--hero-fullstack' : ''}`}
          >
            {heroBubble && character === 'sunglasses' ? (
              <>
                <span>Yeah, I'm fullstack. I </span>
                <span>suffer on both ends </span>
                <span>btw <strong>I am 23</strong></span>
              </>
            ) : meta.speech}
          </p>
        ) : null}
      </span>
      {showChip ? (
        <span className="home-character__chip">{meta.chip}</span>
      ) : null}
    </div>
  )
}
