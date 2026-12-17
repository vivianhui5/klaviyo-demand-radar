import { useEffect } from "react";

/** Sets the browser tab title to "<title> · Demand Radar". */
export function useDocumentTitle(title: string): void {
  useEffect(() => {
    document.title = `${title} · Demand Radar`;
  }, [title]);
}
