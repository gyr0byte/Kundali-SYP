import { createContext, useContext, useLayoutEffect, useRef, useState, type ReactNode } from "react";

const Revealing = createContext(false);

// Split at whitespace only, keeping Devanagari clusters and original separators intact.
export function AnswerText({ children }: { children: string }) {
  const animated = useContext(Revealing);
  if (!animated) return children;
  const groups = children.match(/(?:\s*\S+\s*){1,3}/gu) ?? [children];
  return <>
    <span className="sr-only">{children}</span>
    <span aria-hidden="true">{groups.map((group, i) => <span key={i} data-phrase="">{group}</span>)}</span>
  </>;
}

// The parent only mounts this after a complete, validated API response.
// Directly schedule visibility of the visual copy, leaving the accessible text stable.
export function VerifiedReply({ fresh, showAll, children }: {
  fresh: boolean; showAll: string; children: ReactNode;
}) {
  const root = useRef<HTMLDivElement>(null);
  const [done, setDone] = useState(!fresh);
  const playing = fresh && !done;
  useLayoutEffect(() => {
    if (!playing || !root.current) return;
    const nodes = Array.from(root.current.querySelectorAll<HTMLElement>("[data-phrase]"));
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const finish = () => setDone(true);
    const step = Math.max(1, Math.ceil(nodes.length / 26));
    let cursor = step;
    nodes.forEach((el, i) => { el.hidden = i >= cursor; });
    const timer = window.setInterval(() => {
      for (const node of nodes.slice(cursor, cursor + step)) node.hidden = false;
      cursor += step;
      if (cursor >= nodes.length) finish();
    }, 100);
    motion.addEventListener("change", finish);
    if (motion.matches || nodes.length <= 1) queueMicrotask(finish);
    return () => {
      window.clearInterval(timer);
      motion.removeEventListener("change", finish);
    };
  }, [playing]);
  if (process.env.NEXT_PUBLIC_ASSISTANT_PROTOTYPE_ENABLED !== "true") return children;
  return <div ref={root} className="chat-verified">
    {playing && <button className="chat-skip" type="button" onClick={() => setDone(true)}>{showAll}</button>}
    <Revealing.Provider value={playing}>{children}</Revealing.Provider>
  </div>;
}

export function Transcript({ children, pending, label, jump, identity }: {
  children: ReactNode; pending: boolean; label: string; jump: string; identity: string;
}) {
  const view = useRef<HTMLDivElement>(null);
  const content = useRef<HTMLDivElement>(null);
  const following = useRef(true);
  const [away, setAway] = useState(false);

  useLayoutEffect(() => {
    const box = view.current!;
    let previous = box.scrollTop;
    let frame = 0;
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const scroll = () => {
      if (box.scrollTop < previous - 1) following.current = false;
      if (!following.current) return;
      const distance = box.scrollHeight - box.clientHeight - box.scrollTop;
      if (distance <= 0) return;
      box.scrollTop += motion.matches || distance < 4 ? distance : Math.ceil(distance * .32);
      previous = box.scrollTop;
      frame = requestAnimationFrame(scroll);
    };
    const resize = new ResizeObserver(() => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(scroll);
    });
    function onScroll() {
      if (box.scrollTop < previous) following.current = false;
      if (box.scrollHeight - box.clientHeight - box.scrollTop < 4) following.current = true;
      previous = box.scrollTop;
      setAway(!following.current);
    }
    if (pending) {
      following.current = true;
      queueMicrotask(() => setAway(false));
    }
    box.addEventListener("scroll", onScroll);
    resize.observe(content.current!);
    resize.observe(box);
    return () => {
      box.removeEventListener("scroll", onScroll);
      resize.disconnect();
      cancelAnimationFrame(frame);
    };
  }, [identity, pending]);
  return <div className="chat-window">
    <div className="chat-scroll" ref={view} role="region" aria-label={label} tabIndex={0}
      onWheel={e => { if (e.deltaY < 0) following.current = false; }}>
      <div ref={content}>{children}</div>
    </div>
    {away && <button className="chat-jump chat-action" type="button" onClick={() => {
      following.current = true;
      setAway(false);
      const box = view.current!;
      box.scrollTo({ top: box.scrollHeight, behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth" });
    }}>{jump} ↓</button>}
  </div>;
}
