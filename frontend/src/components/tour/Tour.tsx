import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { useOverview } from "../../api/hooks";
import { Button } from "../ui/Button";
import { Icon } from "../ui/Icon";
import { clampToView, placeCard, type Box, type Point } from "./placement";
import { CHAPTERS, STEPS, routeOf, stepAt, type TourContext } from "./steps";
import { TourCtx, type TourApi } from "./tourContext";
import "./Tour.css";

/** The first of the step's targets that is on the page and visible (not inside a closed panel). */
function find(target: string | string[] | undefined): HTMLElement | null {
  for (const id of [target ?? []].flat()) {
    const el = document.querySelector<HTMLElement>(`[data-tour="${id}"]`);
    if (el && el.getClientRects().length > 0) return el;
  }
  return null;
}

/** How long to say "Loading this page…" before treating the target as absent. */
const WAIT_MS = 5000;

/** The link or button inside a navigation step's target: what "click it" means. */
const clickableIn = (el: HTMLElement) =>
  el.matches("a, button") ? el : el.querySelector<HTMLElement>("a, button");

/** Controls that use the arrow keys themselves (a select, a text field, a focused button). */
const INTERACTIVE = "input, textarea, select, button, [contenteditable]:not([contenteditable='false'])";

const sameBox = (a: Box | null, b: Box | null) =>
  a === b ||
  (!!a &&
    !!b &&
    Math.round(a.top) === Math.round(b.top) &&
    Math.round(a.left) === Math.round(b.left) &&
    Math.round(a.width) === Math.round(b.width) &&
    Math.round(a.height) === Math.round(b.height));

/**
 * Provides `useTour().start()` and renders the tour over the app. Open it at a given
 * step with `?tour=N` (1-based), which helps when recording a demo.
 */
export function TourProvider({ children }: { children: ReactNode }) {
  const [index, setIndex] = useState<number | null>(null);
  const [params] = useSearchParams();
  const api = useMemo<TourApi>(
    () => ({
      start: (step = 0) => {
        setIndex(step);
      },
    }),
    [],
  );

  // `?tour=N` opens the tour at step N. Handled while rendering (not in an effect)
  // so the first paint already shows the tour; the overlay drops the parameter
  // when it shows the step's page.
  const requested = params.get("tour");
  const [handled, setHandled] = useState<string | null>(null);
  if (requested !== handled) {
    setHandled(requested);
    if (requested !== null) {
      const n = Number(requested);
      setIndex(Number.isInteger(n) && n >= 1 && n <= STEPS.length ? n - 1 : 0);
    }
  }

  return (
    <TourCtx.Provider value={api}>
      {children}
      {index !== null && (
        <TourOverlay
          index={index}
          onIndex={setIndex}
          onClose={() => {
            setIndex(null);
          }}
        />
      )}
    </TourCtx.Provider>
  );
}

interface OverlayProps {
  index: number;
  onIndex: (i: number) => void;
  onClose: () => void;
}

function TourOverlay({ index, onIndex, onClose }: OverlayProps) {
  const navigate = useNavigate();
  const location = useLocation();
  const overview = useOverview().data;
  // The product and order the user opened during the tour, for the steps that follow.
  const [opened, setOpened] = useState<Partial<Record<"productPath" | "orderPath", string>>>({});
  // An open modal <dialog> (the preview drawer) puts everything outside it out of reach,
  // so the tour renders inside it while one is open.
  const [host, setHost] = useState<HTMLDialogElement | null>(null);
  const [box, setBox] = useState<Box | null>(null);
  const [gaveUp, setGaveUp] = useState<number | null>(null);
  const [cardSize, setCardSize] = useState({ width: 380, height: 220 });
  const [view, setView] = useState({ width: window.innerWidth, height: window.innerHeight });
  // Once dragged, the card stays where it was dropped for the rest of the tour.
  const [pinned, setPinned] = useState<Point | null>(null);
  // Hidden: the tour shrinks to a Resume pill so the page can be shown and used freely.
  const [hidden, setHidden] = useState(false);
  const cardRef = useRef<HTMLDivElement>(null);
  // Read by the drag handler while it runs, so a resize mid-drag still clamps correctly.
  const viewRef = useRef(view);
  const step = stepAt(index);

  const fallbackProduct = useMemo(() => {
    const top = [...(overview?.products ?? [])].sort(
      (a, b) => b.revenue_at_risk - a.revenue_at_risk,
    )[0];
    return top ? `/products/${encodeURIComponent(top.sku)}` : "/";
  }, [overview]);
  const ctx: TourContext = {
    summary: overview?.summary,
    productPath: opened.productPath ?? fallbackProduct,
    orderPath: opened.orderPath ?? "/purchase-orders",
  };

  const go = (i: number) => {
    if (i < 0) return;
    if (i >= STEPS.length) onClose();
    else onIndex(i);
  };

  /** Next: on a navigation step, click the link for the user so the app really navigates. */
  const next = () => {
    const el = step.click ? find(step.target) : null;
    const link = el && clickableIn(el);
    // A toggle that is already open (e.g. Choose signals on the way back) stays open.
    if (link && link.getAttribute("aria-expanded") !== "true") link.click();
    else go(index + 1);
  };

  // Document listeners read the latest handlers through a ref, so they subscribe once.
  const latest = useRef({ go, next, index });
  useEffect(() => {
    latest.current = { go, next, index };
  });

  // Show the step's page.
  const route = routeOf(step, ctx);
  useEffect(() => {
    // Leaving the preview drawer's step closes it (its close event updates the page's state).
    if (!step.inDialog)
      for (const dialog of document.querySelectorAll<HTMLDialogElement>("dialog[open]")) dialog.close();
    // One navigation, so dropping ?tour can't undo the move to the step's page.
    const search = new URLSearchParams(location.search);
    const hadTour = search.has("tour");
    search.delete("tour");
    if (hidden) return;
    if (route && location.pathname !== route) void navigate(route);
    else if (hadTour) void navigate({ search: search.toString() }, { replace: true });
    // Only when the step changes, its page becomes known (a product step opened by
    // ?tour=N waits for the product list) or the tour comes back from hidden: the
    // user may browse elsewhere mid-step.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [index, hidden, route]);

  // Track the target. Pages load data and charts render late, so poll its box
  // rather than measuring once; only re-render when it actually moved.
  useEffect(() => {
    if (hidden) return;
    let scrolled = false;
    let opened = false;
    const tick = () => {
      // Open what hides the target, unless its first choice already shows (Preview,
      // say, mustn't run twice; a fallback showing doesn't count).
      if (step.opens && !opened && !find([step.target ?? []].flat()[0])) {
        const toggle = find(step.opens);
        if (toggle) {
          opened = true;
          if (toggle.getAttribute("aria-expanded") !== "true") toggle.click();
        }
      }
      const el = find(step.target);
      if (el && !scrolled) {
        scrolled = true;
        if (!el.closest(".sidebar")) el.scrollIntoView({ block: "center" });
        const key = step.remembers;
        const href = key && clickableIn(el)?.getAttribute("href");
        if (key && href) {
          setOpened((prev) => ({ ...prev, [key]: href }));
        }
      }
      const dialog = document.querySelector<HTMLDialogElement>("dialog[open]");
      setHost((prev) => (prev === dialog ? prev : dialog));
      const rect = el ? el.getBoundingClientRect() : null;
      setBox((prev) => (sameBox(prev, rect) ? prev : rect));
    };
    const first = window.setTimeout(tick, 0);
    const timer = window.setInterval(tick, 200);
    const patience = window.setTimeout(() => {
      setGaveUp(index);
    }, WAIT_MS);
    return () => {
      window.clearTimeout(first);
      window.clearTimeout(patience);
      window.clearInterval(timer);
    };
  }, [step, index, hidden]);

  // The card's size depends on the step's text; placement needs it.
  useEffect(() => {
    const el = cardRef.current;
    if (!el) return;
    const observer = new ResizeObserver(() => {
      const { width, height } = el.getBoundingClientRect();
      setCardSize({ width, height });
    });
    observer.observe(el);
    return () => {
      observer.disconnect();
    };
  }, [host, hidden]);

  useEffect(() => {
    cardRef.current
      ?.querySelector<HTMLButtonElement>(".tour-buttons .btn-primary")
      ?.focus({ preventScroll: true });
  }, [index, host, hidden]);

  useEffect(() => {
    const onResize = () => {
      viewRef.current = { width: window.innerWidth, height: window.innerHeight };
      setView(viewRef.current);
    };
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
    };
  }, []);

  // Navigation steps continue when the link in the target is clicked, by the user or by Next.
  useEffect(() => {
    if (!step.click || hidden) return;
    const onClick = (e: MouseEvent) => {
      const el = find(step.target);
      const link = el && clickableIn(el);
      if (link && e.target instanceof Node && link.contains(e.target)) {
        window.setTimeout(() => {
          const { go: goTo, index: at } = latest.current;
          goTo(at + 1);
        }, 0);
      }
    };
    document.addEventListener("click", onClick, true);
    return () => {
      document.removeEventListener("click", onClick, true);
    };
  }, [step, hidden]);

  useEffect(() => {
    if (hidden) return;
    const hide = () => {
      setHidden(true);
    };
    const onKey = (e: KeyboardEvent) => {
      const target = e.target instanceof HTMLElement ? e.target : null;
      if (target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement) return;
      // Arrows belong to the page's own controls (a select, a tab list), except in the tour card.
      const inCard = !!target && !!cardRef.current?.contains(target);
      const pageControl = !!target && !inCard && !!target.closest(INTERACTIVE);
      if (pageControl && (e.key === "ArrowRight" || e.key === "ArrowLeft")) return;
      const { go: goTo, next: forward, index: at } = latest.current;
      if (e.key === "ArrowRight") forward();
      else if (e.key === "ArrowLeft") goTo(at - 1);
      else if (e.key === "Escape") hide();
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
    };
  }, [hidden]);

  const onGripDown = (e: ReactPointerEvent<HTMLElement>) => {
    if (e.button !== 0 || !cardRef.current) return;
    const start = cardRef.current.getBoundingClientRect();
    const dx = e.clientX - start.left;
    const dy = e.clientY - start.top;
    const grip = e.currentTarget;
    grip.setPointerCapture(e.pointerId);
    cardRef.current.classList.add("dragging");
    const move = (ev: PointerEvent) => {
      setPinned(clampToView({ top: ev.clientY - dy, left: ev.clientX - dx }, start, viewRef.current));
    };
    // Released, or taken away by the browser (a scroll gesture, a system dialog).
    const end = () => {
      cardRef.current?.classList.remove("dragging");
      grip.removeEventListener("pointermove", move);
      grip.removeEventListener("pointerup", end);
      grip.removeEventListener("pointercancel", end);
    };
    grip.addEventListener("pointermove", move);
    grip.addEventListener("pointerup", end);
    grip.addEventListener("pointercancel", end);
  };

  const waiting = !!step.target && !box && gaveUp !== index;
  const pos = pinned ? clampToView(pinned, cardSize, view) : placeCard(box, cardSize, view, step.place);
  const pad = 6;

  if (hidden)
    return createPortal(
      <div className="tour-pill" role="region" aria-label="Tour paused">
        <Button
          variant="primary"
          size="sm"
          icon="player-play"
          onClick={() => {
            setHidden(false);
          }}
        >
          Resume tour
        </Button>
        <span className="tour-pill-where">
          {CHAPTERS[step.chapter]} · {index + 1} of {STEPS.length}
        </span>
        <Button variant="ghost" size="sm" icon="x" aria-label="Close tour" onClick={onClose} />
      </div>,
      // On the page, not in a dialog: the drawer may close while the tour is hidden.
      document.body,
    );

  return createPortal(
    <div className="tour">
      <div
        className={box ? "tour-spot" : "tour-spot tour-spot-none"}
        style={
          box
            ? {
                top: box.top - pad,
                left: box.left - pad,
                width: box.width + pad * 2,
                height: box.height + pad * 2,
              }
            : undefined
        }
      />
      <div
        ref={cardRef}
        className={step.wide ? "tour-card tour-card-wide" : "tour-card"}
        role="dialog"
        aria-labelledby="tour-title"
        style={{ top: pos.top, left: pos.left }}
      >
        <div className="tour-tools">
          {pinned && (
            <Button
              variant="ghost"
              size="sm"
              icon="pin"
              aria-label="Put the card back next to the highlight"
              title="Put the card back next to the highlight"
              onClick={() => {
                setPinned(null);
              }}
            />
          )}
          <Button
            variant="ghost"
            size="sm"
            icon="eye-off"
            aria-label="Hide the tour to look around"
            title="Hide the tour to look around"
            onClick={() => {
              setHidden(true);
            }}
          />
          <Button variant="ghost" size="sm" icon="x" aria-label="Close tour" onClick={onClose} />
        </div>
        <ol
          className="tour-timeline"
          aria-label="Tour chapters"
          onPointerDown={onGripDown}
          title="Drag to move"
        >
          {CHAPTERS.map((name, i) => (
            <li
              key={name}
              className={i === step.chapter ? "on" : i < step.chapter ? "done" : undefined}
              aria-current={i === step.chapter ? "step" : undefined}
            >
              <span className="tour-dot" aria-hidden="true">
                {i < step.chapter && <Icon name="check" />}
              </span>
              {name}
            </li>
          ))}
        </ol>
        {/* Only the step's text is announced as it changes, not the controls around it. */}
        <div aria-live="polite">
          <h2 id="tour-title">{step.title}</h2>
          <div className="tour-body">{step.body(ctx)}</div>
        </div>
        {waiting && <p className="tour-waiting subtle">Loading this page…</p>}
        <div className="tour-foot">
          <span className="tour-count subtle">
            {index + 1} of {STEPS.length}
          </span>
          <div className="tour-buttons">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                if (index === 0) onClose();
                else go(index - 1);
              }}
            >
              {index === 0 ? "Skip" : "Back"}
            </Button>
            <Button variant="primary" size="sm" onClick={next}>
              {step.next ?? "Next"}
            </Button>
          </div>
        </div>
      </div>
    </div>,
    host ?? document.body,
  );
}
