"use client";

import { LazyMotion, MotionConfig, domAnimation, useReducedMotion } from "motion/react";
import type { MotionProps } from "motion/react";
import type { ReactNode } from "react";
import { heritageMotion, type HeritageMotionPattern } from "@/lib/design/heritage-motion";

const loadLayoutFeatures = () =>
  import("./heritage-layout-features").then(({ default: features }) => features);
const still: MotionProps = { initial: false, transition: { duration: 0 } };

/** Scope Motion to the part of the application using these patterns. */
export function HeritageMotionProvider({
  children,
  sharedLayout = false,
}: {
  children: ReactNode;
  sharedLayout?: boolean;
}) {
  return (
    <MotionConfig reducedMotion="user">
      <LazyMotion features={sharedLayout ? loadLayoutFeatures : domAnimation} strict>
        {children}
      </LazyMotion>
    </MotionConfig>
  );
}

/** Pair with a persistent native control and a static selected or open state. */
export function useHeritageMotion(pattern: HeritageMotionPattern): MotionProps {
  const reduced = useReducedMotion();
  // Maintain a still first paint until the browser preference is available.
  return reduced === false ? heritageMotion[pattern] : still;
}
