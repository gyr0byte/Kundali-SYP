"use client";

import type { ReactNode } from "react";
import { div as MotionDiv, h1 as MotionH1, p as MotionP } from "motion/react-m";
import { HeritageMotionProvider, useHeritageMotion } from "@/components/design/HeritageMotionProvider";
import type { HeritageMotionPattern } from "@/lib/design/heritage-motion";

function HeroBeats({ category, title, accent, intro, children }: {
  category: string;
  title: string;
  accent: string;
  intro: string;
  children: ReactNode;
}) {
  const entrance = useHeritageMotion("cinematic");
  const beat = (delay: number) => ({
    ...entrance,
    transition: { ...entrance.transition, delay: entrance.animate ? delay : 0 },
  });
  return <>
    <MotionP {...beat(0)} className="micro">{category}</MotionP>
    <MotionH1 {...beat(.045)} id="hero-title"><span>{title}</span>{" "}<span>{accent}</span></MotionH1>
    <MotionP {...beat(.1)} className="hero-summary">{intro}</MotionP>
    <MotionDiv {...beat(.155)} className="hero-actions">{children}</MotionDiv>
  </>;
}

export function HeroEntrance(props: Parameters<typeof HeroBeats>[0]) {
  return <HeritageMotionProvider><HeroBeats {...props} /></HeritageMotionProvider>;
}

export function MotionPanel({ children, className, pattern }: {
  children: ReactNode;
  className?: string;
  pattern: HeritageMotionPattern;
}) {
  const motion = useHeritageMotion(pattern);
  return <MotionDiv {...motion} className={className}>{children}</MotionDiv>;
}

export function SectionEntrance({ children, className }: { children: ReactNode; className: string }) {
  return <HeritageMotionProvider>
    <MotionPanel pattern="section" className={className}>{children}</MotionPanel>
  </HeritageMotionProvider>;
}
