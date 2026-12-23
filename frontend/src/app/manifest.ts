import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    id: "/",
    name: "Kundali | कुण्डली",
    short_name: "Kundali",
    start_url: "/",
    scope: "/",
    display: "standalone",
    background_color: "#111219",
    theme_color: "#111219",
    icons: [
      { src: "/brand/app-192.png", sizes: "192x192", type: "image/png" },
      { src: "/brand/app-512.png", sizes: "512x512", type: "image/png" },
      { src: "/brand/mask-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
