import { readFileSync } from "node:fs";
import { test, expect } from "@playwright/test";

// Relative luminance and contrast from WCAG 2.2, sRGB.
function luminance(hex: string) {
  const channels = [1, 3, 5]
    .map((offset) => parseInt(hex.slice(offset, offset + 2), 16) / 255)
    .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return channels[0] * 0.2126 + channels[1] * 0.7152 + channels[2] * 0.0722;
}
for (const theme of [":root", ".dark"]) {
  test(theme + " text and status colors meet AA on both surfaces", () => {
    const css = readFileSync("src/app/globals.css", "utf8");
    const block = css.split(theme + " {")[1].split("}")[0];
    const tokens = Object.fromEntries(
      Array.from(block.matchAll(/--([a-z]+):\s*(#[a-f0-9]{6})/gi), (match) => [
        match[1],
        luminance(match[2]),
      ]),
    );
    for (const name of [
      "text",
      "classical",
      "quantum",
      "verified",
      "warning",
      "error",
    ]) {
      for (const surface of ["surface", "background"]) {
        const a = tokens[name],
          b = tokens[surface];
        expect(
          (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05),
          name + " on " + surface,
        ).toBeGreaterThanOrEqual(4.5);
      }
    }
  });
}
