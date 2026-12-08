"use client";

import { div as MotionDiv } from "motion/react-m";
import type { ReactNode } from "react";
import { HeritageMotionProvider, useHeritageMotion } from "./HeritageMotionProvider";

function Reveal({ children, className }: { children: ReactNode; className?: string }) {
  const motion = useHeritageMotion("evidenceDisclosure");
  return <MotionDiv className={className} {...motion}>{children}</MotionDiv>;
}

export function OperationalReveal({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <HeritageMotionProvider>
      <Reveal className={className}>{children}</Reveal>
    </HeritageMotionProvider>
  );
}
