// An icon in its circle (model/card-layout.ts circleIcon, docs/ICONS.md "An icon in its circle"): the box ESPHome built
// where the tables hold it, the estimate from the outline where they do not (a shape stored without its bits, an own
// icon the add-on had no boxes of), and a screen's own icons once the add-on hands their boxes over (knowGlyphs).
// tests/test_icon_glyphs.py holds every glyph of the set on every board to the firmware's center_icon.
import { describe, expect, it } from "vitest";
import { cardLook, circleIcon, inkBox, knowGlyphs, knowInk } from "../src/model/card-layout";
import boards from "../../screen_manager/app/boards.json";

const e1001 = (boards as Record<string, any>).reterminale1001;

describe("an icon in its circle", () => {
  it("takes the face the glass gives it from the box ESPHome built", () => {
    // The bulb on the E1001's glass of ink: built at 31 px and 1 bit it fits its 40 px circle; its outline's box does not.
    const look = cardLook(e1001);
    expect(inkBox("F0335", 31, 1)?.built).toBe(true);
    expect(circleIcon(look, "F0335", 40).icon).toBe(31);
    expect(circleIcon({ ...look, iconBpp: undefined }, "F0335", 40).icon).toBe(19);
  });

  it("estimates the box from the outline for a shape stored without its bits", () => {
    const look = cardLook({ ...e1001, icon_bpp: undefined });
    const placed = circleIcon(look, "F0335", 40);
    expect(placed.ink?.built).toBe(false);
    expect(placed.ink?.w).toBeGreaterThan(0);
  });

  it("puts the ink's left edge at half the circle less half the box, a play triangle a sixth further", () => {
    const look = cardLook(e1001);
    const bulb = circleIcon(look, "F0335", 40), box = inkBox("F0335", bulb.icon, 1)!;
    expect(bulb.ink).toMatchObject({ x: 20 - Math.trunc(box.w / 2), y: 20 - Math.trunc(box.h / 2), w: box.w, h: box.h });
    const play = circleIcon(look, "F040A", 40), triangle = inkBox("F040A", play.icon, 1)!;
    expect(play.ink?.x).toBe(20 - Math.trunc(triangle.w / 2) + Math.trunc((triangle.w + 3) / 6));
  });

  it("keeps the plain middle for a glyph it knows nothing of", () => {
    expect(circleIcon(cardLook(e1001), "F9999", 40)).toEqual({ icon: 31, dx: 0, dy: 0, ink: null });
  });

  it("measures a screen's own icon by the boxes the add-on sends, and by its outline before", () => {
    const look = cardLook(e1001);
    knowInk("F04CF", [21, 21, 491, 491]);
    expect(inkBox("F04CF", 31, 1)?.built).toBe(false);
    knowGlyphs({ codes: ["F04CF"], faces: { "31/1": String.fromCharCode(48 + 26, 48 + 27), "19/1": String.fromCharCode(48 + 16, 48 + 17) } });
    expect(inkBox("F04CF", 31, 1)).toEqual({ w: 26, h: 27, built: true });
    // Its corners reach past 78 % of the circle at 31 px, so it takes the keys' face, by that face's own box.
    expect(circleIcon(look, "F04CF", 40)).toMatchObject({ icon: 19, ink: { x: 12, y: 12, w: 16, h: 17, built: true } });
  });
});
