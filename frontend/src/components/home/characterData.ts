import bangs from '../../assets/home/peep-bangs.svg'
import shrug from '../../assets/home/peep-shrug.svg'
import sunglasses from '../../assets/home/peep-sunglasses.svg'

export const HOME_CHARACTERS = {
  sunglasses: {
    src: sunglasses,
    chip: 'full-stack developer',
    speech: "Yeah, I'm fullstack. I suffer on both ends btw I am 23",
    tail: 'right',
  },
  shrug: {
    src: shrug,
    chip: 'product manager',
    speech: '"Me pretending this roadmap isn\'t held together by vibes."',
    tail: 'left',
  },
  bangs: {
    src: bangs,
    chip: 'product designer',
    speech:
      'My job is 10% design, 90% explaining why blue is not just blue.',
    tail: 'left',
  },
} as const

export type HomeCharacterId = keyof typeof HOME_CHARACTERS

/** Figma custom spring: stiffness, damping, mass, duration. */
export const CHARACTER_SPRING = {
  stiffness: 32,
  damping: 10,
  mass: 1,
  durationMs: 1200,
} as const
