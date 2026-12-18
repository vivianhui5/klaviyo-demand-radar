/** Where the tour card goes relative to the highlighted element. Pure, so it is unit tested. */

export interface Box {
  top: number;
  left: number;
  width: number;
  height: number;
}

export interface Size {
  width: number;
  height: number;
}

export interface Point {
  top: number;
  left: number;
}

export type Side = "below" | "above" | "right" | "left";

const MARGIN = 12;
const GAP = 16;

const clamp = (value: number, low: number, high: number) =>
  Math.min(Math.max(value, low), Math.max(low, high));

/** Keep a dragged card fully on screen, e.g. after the window shrinks. */
export function clampToView(point: Point, card: Size, view: Size): Point {
  return {
    top: clamp(point.top, MARGIN, view.height - card.height - MARGIN),
    left: clamp(point.left, MARGIN, view.width - card.width - MARGIN),
  };
}

/**
 * Try the preferred side, then the others, and take the first spot where the whole
 * card fits on screen. With no target the card is centred; if nothing fits it goes in
 * the bottom-right corner rather than covering the target's top edge.
 */
export function placeCard(target: Box | null, card: Size, view: Size, prefer: Side = "below"): Point {
  if (!target) {
    return {
      top: Math.max(24, (view.height - card.height) / 2),
      left: Math.max(MARGIN, (view.width - card.width) / 2),
    };
  }
  const right = target.left + target.width;
  const bottom = target.top + target.height;
  const spots: Record<Side, Point> = {
    below: { top: bottom + GAP, left: target.left },
    above: { top: target.top - card.height - GAP, left: target.left },
    right: { top: Math.max(MARGIN, target.top - 8), left: right + GAP },
    left: { top: Math.max(MARGIN, target.top), left: target.left - card.width - GAP },
  };
  const order: Side[] = [prefer, "below", "above", "right", "left"];
  const fits = (p: Point) =>
    p.top >= MARGIN &&
    p.top + card.height <= view.height - MARGIN &&
    p.left >= MARGIN &&
    p.left + card.width <= view.width - MARGIN;
  for (const side of order) {
    // Above or below, slide along the target to stay on screen. Never slide a
    // side placement back over the target it points at.
    const spot =
      side === "below" || side === "above"
        ? { ...spots[side], left: clamp(spots[side].left, MARGIN, view.width - card.width - MARGIN) }
        : spots[side];
    if (fits(spot)) return spot;
  }
  return { top: view.height - card.height - MARGIN, left: view.width - card.width - MARGIN };
}
