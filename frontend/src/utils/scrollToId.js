/** Brings an element that is about to appear into view, such as an error above the button. */
export function scrollToId(id) {
  requestAnimationFrame(() => {
    document.getElementById(id)?.scrollIntoView?.({ block: "center" });
  });
}
