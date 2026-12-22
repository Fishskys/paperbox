import { createRoot } from "react-dom/client";
import App from "./App";
import "antd/dist/reset.css";
import "./style.css";

// Ant also generates native titles for options, selected values and pagination in portals.
document.addEventListener("pointerover", (event) => {
  for (const node of event.composedPath()) {
    if (node instanceof HTMLElement && node.title) node.removeAttribute("title");
  }
}, true);

createRoot(document.getElementById("root")!).render(<App />);
