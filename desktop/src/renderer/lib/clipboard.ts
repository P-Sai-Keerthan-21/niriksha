/** The clipboard permission is refused for the whole program, so the older way is used. */
export function copyText(text: string): void {
  const listener = (event: ClipboardEvent): void => {
    event.preventDefault();
    event.clipboardData?.setData("text/plain", text);
  };
  document.addEventListener("copy", listener);
  document.execCommand("copy");
  document.removeEventListener("copy", listener);
}
