import { createContext, useContext } from "react";

export interface TourApi {
  /** Open the tour at a step (0-based), first step by default. */
  start: (step?: number) => void;
}

export const TourCtx = createContext<TourApi>({
  start: () => {
    /* no tour mounted */
  },
});

export const useTour = () => useContext(TourCtx);
