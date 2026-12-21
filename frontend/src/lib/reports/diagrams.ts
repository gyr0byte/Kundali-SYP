import { NORTH_HOUSE_POINTS, SOUTH_SIGN_CELLS } from "@/lib/kundali/chart-grid";
import { PLANET_LABELS, ZODIAC_SIGNS } from "@/lib/kundali/constants";
import { getWholeSignHouseMap } from "@/lib/kundali/chart-helpers";
import type { Locale } from "@/lib/kundali/types";
import { clay, ink, margin, type Paper, width, wine } from "./paper";

type Diagram = {
  label: string;
  asc: number | null;
  placements: { planet: string; sign_index: number | null }[];
  south?: boolean;
};

// Use the workspace's fixed houses and signs. Keep degrees and motion in
// the table so even a crowded sign has room for its abbreviated labels.
export function diagrams(doc: Paper, locale: Locale, charts: [Diagram, Diagram]) {
  doc.block(278, (ctx, y) => {
    const size = 244;
    charts.forEach(({ label, asc, placements, south }, index) => {
      const left = margin + index * (width - size);
      ctx.save();
      ctx.translate(left, y);
      ctx.textAlign = "center";
      ctx.fillStyle = wine;
      ctx.font = `650 12px ${doc.fonts.body}`;
      ctx.fillText(label, size / 2, 13);
      ctx.translate(0, 23);
      ctx.scale(size / 344, size / 344);
      ctx.translate(-8, -8);
      ctx.fillStyle = "#fff9f0";
      ctx.fillRect(8, 8, 344, 344);
      ctx.lineWidth = 1.3;
      ctx.strokeStyle = "#896852";
      ctx.strokeRect(8, 8, 344, 344);
      const houses = asc === null ? [] : getWholeSignHouseMap(asc);
      const cell = (sign: number, x: number, cy: number, name: string) => {
        const glyph = locale === "ne" ? "glyphNe" : "glyphEn";
        const bodies = placements.filter(p => p.sign_index === sign).map(p => PLANET_LABELS[p.planet][glyph]);
        if (sign === asc) bodies.unshift(PLANET_LABELS.Lagna[glyph]);
        const lines = [name];
        const perLine = bodies.length > 6 ? 4 : bodies.length > 4 ? 3 : 2;
        for (let i = 0; i < bodies.length; i += perLine) lines.push(bodies.slice(i, i + perLine).join(" "));
        const step = lines.length > 3 ? 13 : 16;
        lines.forEach((value, i) => {
          ctx.fillStyle = i === 0 ? clay : ink;
          ctx.font = `650 ${lines.length > 3 ? 11 : 13}px ${doc.fonts.body}`;
          const max = south ? 78 : lines.length > 3 && i === 3 ? 36 : 53;
          ctx.fillText(value, x, cy + (i - (lines.length - 1) / 2) * step + 4, max);
        });
      };
      if (south || asc === null) {
        for (const { signIndex, col, row } of SOUTH_SIGN_CELLS) {
          ctx.strokeRect(8 + col * 86, 8 + row * 86, 86, 86);
          const sign = ZODIAC_SIGNS[signIndex][locale === "ne" ? "shortNe" : "shortEn"];
          const house = houses.indexOf(signIndex) + 1;
          cell(signIndex, 51 + col * 86, 51 + row * 86, house ? `${sign} · ${house}` : sign);
        }
        ctx.fillStyle = wine;
        ctx.font = `600 17px ${doc.fonts.body}`;
        ctx.fillText(asc === null ? label : (locale === "ne" ? "कुण्डली" : "Kundali"), 180, 185, 155);
      } else {
        ctx.stroke(new Path2D("M8 8L352 352M352 8L8 352M180 8L352 180L180 352L8 180Z"));
        for (const point of NORTH_HOUSE_POINTS) {
          const sign = houses[point.house - 1];
          cell(sign, point.x, point.y, String(sign + 1));
        }
      }
      ctx.restore();
    });
  });
}
