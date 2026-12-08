"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";

type Playback = "fallback" | "ready" | "playing";

function hasTransparentFrame(video: HTMLVideoElement) {
  // Codec support alone cannot tell whether a browser preserves the alpha plane.
  const canvas = document.createElement("canvas");
  canvas.width = 64;
  canvas.height = 28;
  const context = canvas.getContext("2d");
  if (!context) return false;
  try {
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    const alpha = (x: number, y: number) => context.getImageData(x, y, 1, 1).data[3];
    return alpha(1, 1) < 16 && alpha(62, 1) < 16 && alpha(32, 14) > 200;
  } catch {
    return false;
  }
}

export function HeroSaturn({ poster, source, labels }: {
  poster: ReactNode;
  source: string;
  labels: { play: string; pause: string };
}) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const userPaused = useRef(false);
  const [eligible, setEligible] = useState(false);
  const [playback, setPlayback] = useState<Playback>("fallback");

  useEffect(() => {
    const video = videoRef.current;
    const hero = video?.closest(".hero");
    if (!video || !hero || !video.canPlayType('video/webm; codecs="vp9"') || !window.IntersectionObserver) return;

    const preference = window.matchMedia("(min-width: 901px) and (prefers-reduced-motion: no-preference)");
    const connection = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection;
    let inView = false;
    let verified = false;
    let unavailable = false;

    const fallback = () => {
      if (unavailable) return;
      unavailable = true;
      video.autoplay = false;
      video.pause();
      video.removeAttribute("src");
      video.load();
      setPlayback("fallback");
      setEligible(false);
    };

    const updatePlayback = () => {
      const mayAnimate = preference.matches && !connection?.saveData && !unavailable;
      setEligible(mayAnimate);
      video.autoplay = mayAnimate && inView && document.visibilityState === "visible" && !userPaused.current;
      if (!video.autoplay) {
        video.pause();
        return;
      }
      if (!video.hasAttribute("src")) {
        video.preload = "auto";
        video.src = source;
      } else if (verified && video.paused) {
        // A policy-rejected autoplay still leaves the button available.
        void video.play().catch(() => {});
      }
    };
    const loaded = () => {
      if (verified || unavailable) return;
      if (!hasTransparentFrame(video)) {
        fallback();
        return;
      }
      verified = true;
      setPlayback(video.paused ? "ready" : "playing");
      updatePlayback();
    };
    const playing = () => { if (verified) setPlayback("playing"); };
    const paused = () => { if (verified) setPlayback("ready"); };
    const visibility = new IntersectionObserver(([entry]) => {
      inView = entry.isIntersecting && entry.intersectionRatio >= .1;
      updatePlayback();
    }, { threshold: .1 });

    video.addEventListener("loadeddata", loaded);
    video.addEventListener("error", fallback);
    video.addEventListener("playing", playing);
    video.addEventListener("pause", paused);
    preference.addEventListener("change", updatePlayback);
    document.addEventListener("visibilitychange", updatePlayback);
    visibility.observe(hero);
    return () => {
      visibility.disconnect();
      preference.removeEventListener("change", updatePlayback);
      document.removeEventListener("visibilitychange", updatePlayback);
      video.removeEventListener("loadeddata", loaded);
      video.removeEventListener("error", fallback);
      video.removeEventListener("playing", playing);
      video.removeEventListener("pause", paused);
      video.autoplay = false;
      video.pause();
      video.removeAttribute("src");
      video.load();
    };
  }, [source]);

  const showVideo = eligible && playback !== "fallback";
  const togglePlayback = () => {
    const video = videoRef.current;
    if (!video) return;
    userPaused.current = !video.paused;
    video.autoplay = !userPaused.current;
    if (userPaused.current) video.pause();
    else void video.play().catch(() => {});
  };

  return <>
    <div className="hero-planet" data-animated={showVideo} aria-hidden="true">
      <div className="hero-planet-haze" />
      <div className="hero-saturn-media">
        {poster}
        <video ref={videoRef} width={1328} height={586} autoPlay loop muted playsInline preload="none" disablePictureInPicture />
      </div>
    </div>
    {showVideo && <button className="hero-motion-control" type="button" onClick={togglePlayback} aria-label={labels[playback === "playing" ? "pause" : "play"]}>
      <svg aria-hidden="true" focusable="false" width="16" height="16" viewBox="0 0 16 16" fill="currentColor">
        {playback === "playing" ? <path d="M4 3h2.5v10H4zM9.5 3H12v10H9.5z" /> : <path d="M5 3v10l8-5z" />}
      </svg>
    </button>}
  </>;
}
