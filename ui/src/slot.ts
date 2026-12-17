import { createContext } from "react";

/** The canvas header's tool slot, above the scrolling body: a view that has controls a person reaches for while
 *  reading, the Mapping and Preview tabs and Approve and load, renders them there through a portal, so they stay
 *  put while the view scrolls. Null outside the canvas, where a view renders them in place. */
export const CanvasTools = createContext<HTMLElement | null>(null);
