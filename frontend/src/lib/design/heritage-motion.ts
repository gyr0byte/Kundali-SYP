import type { MotionProps } from "motion/react";

const quick = 0.14;
const interactive = 0.17;
const disclosure = 0.22;
const selection = 0.26;
const section = 0.38;
const entrance = 0.6;
const ease: [number, number, number, number] = [0.22, 1, 0.36, 1];

/**
 * Seconds match the interactive and entrance CSS tokens. Contents stay visible
 * before hydration and during movement. Use only in the designated surfaces.
 */
export const heritageMotion = {
  cinematic: {
    initial: false,
    animate: { y: [10, 0] },
    transition: { duration: entrance, ease },
  },
  section: {
    initial: false,
    whileInView: { y: [6, 0] },
    viewport: { once: true, amount: 0.2 },
    transition: { duration: section, ease },
  },
  disclosure: {
    initial: { y: 4 },
    animate: { y: 0 },
    exit: { y: 2 },
    transition: { duration: disclosure, ease },
  },
  sharedLayout: {
    layout: "position",
    transition: { duration: selection, ease },
  },
  planetarySelection: {
    initial: false,
    animate: { scale: [0.98, 1] },
    transition: { duration: selection, ease },
  },
  chartHighlight: {
    initial: false,
    transition: { duration: interactive, ease },
  },
  navigationIndicator: {
    layout: "position",
    transition: { duration: interactive, ease },
  },
  buttonFeedback: {
    whileTap: { scale: 0.98 },
    transition: { duration: quick, ease },
  },
  timeline: {
    initial: false,
    animate: { y: [4, 0] },
    transition: { duration: selection, ease },
  },
  evidenceDisclosure: {
    initial: false,
    animate: { y: [4, 0] },
    transition: { duration: disclosure, ease },
  },
} satisfies Record<string, MotionProps>;

export type HeritageMotionPattern = keyof typeof heritageMotion;
