"use client";
/**
 * Reloads the page's data every few seconds, while the worker is busy with a
 * document. This is the only code of the page that runs in the browser
 * ("use client"): it asks our server for a fresh version of the page, and React
 * swaps in what changed. Once nothing is pending, the page stops rendering this
 * component, and the checking stops.
 */
import { useRouter } from "next/navigation";
import { useEffect } from "react";

export function AutoRefresh({ everySeconds }: { everySeconds: number }) {
  const router = useRouter();
  useEffect(() => {
    const timer = setInterval(() => router.refresh(), everySeconds * 1000);
    return () => clearInterval(timer); // stop when the component goes away
  }, [router, everySeconds]);
  return null; // nothing to show
}
