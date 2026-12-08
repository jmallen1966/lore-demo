import { useState } from "react";
import { Assistant } from "./Assistant";
import { Canvas } from "./Canvas";

export function App() {
  const [canvasTitle] = useState<string | null>(null);
  return (
    <div className="app">
      <header className="brand">
        <img src={import.meta.env.BASE_URL + "lore-dark.png"} alt="Lore" />
      </header>
      <Assistant />
      <Canvas title={canvasTitle} />
    </div>
  );
}
