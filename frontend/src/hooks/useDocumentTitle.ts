import { useEffect } from "react";

/** Sets the browser tab title to "<title> · k:inventory". */
export function useDocumentTitle(title: string): void {
  useEffect(() => {
    document.title = `${title} · k:inventory`;
  }, [title]);
}
