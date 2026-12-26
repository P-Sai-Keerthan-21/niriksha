import "./styles.css";

import { createRoot } from "react-dom/client";

import { App } from "./app/App";

const root = document.getElementById("root");
if (root) {
  void window.app.loadPreferences().then((initial) => {
    createRoot(root).render(<App initial={initial} />);
  });
}
