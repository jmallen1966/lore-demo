import { createRoot } from "react-dom/client";

function App() {
  return (
    <div>
      <strong>Synthetic data</strong>
      <h1>Lore</h1>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
