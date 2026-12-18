# Mockups

Static HTML mockups of the k:inventory UI. They use simulated data and make no network calls besides loading fonts, icons, and Chart.js from public CDNs.

## Viewing

The board loads each screen into a frame, which browsers block for `file://` pages, so serve the folder locally:

```bash
python3 -m http.server 8765 --directory mockups
```

Then open:

- `http://localhost:8765/tour.html`: a full product demo that moves between a simplified Klaviyo and k:inventory, in five chapters: Connect, See, Plan, Act and Order. Navigation steps ask you to click the real tab or sidebar item, so a recording shows how you get around. Use the arrow keys or Next/Back; drag the top of the card to move it (it stays put until you click the pin); Esc closes it and "Take the tour" in the sidebar replays it. Open `tour.html#step=12` to start at a given step.
- `http://localhost:8765/board.html`: a Figma-style canvas with every screen as a frame and the main user flow drawn between them. Drag to pan, Ctrl+scroll to zoom, Shift+1 to fit, double-click a frame to open it.
- `http://localhost:8765/index.html`: a simple list of screens.

| Screen | File |
|---|---|
| Guided tour of the current app | `tour.html` |
| Board: all screens on one canvas | `board.html` |
| Overview: products ranked by supply risk | `overview.html` |
| Product, supply short (calm mode) | `sku-calm.html` |
| Product, overstocked (boost mode) | `sku-boost.html` |
| Forecast accuracy (backtest) | `backtest.html` |
| Actions, plain-language | `actions-review.html` |
| Actions log, tabbed | `log-tabs.html` |
| Actions log | `activity.html` |
| Purchase order | `purchase-order.html` |
| Klaviyo connection (OAuth setup) | `connect.html` |

## Style

The look is meant to sit comfortably next to the Klaviyo web app: white panels on a cool near-white page, charcoal text and primary buttons, neutral grays, blue links, the system font, thin borders, small status tags, and a left sidebar. Design tokens live at the top of `assets/styles.css`. They were sampled from product screenshots in Klaviyo's help center; this is not an official Klaviyo design system, and k:inventory keeps its own name and mark.
