import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./theme.css";
import "./app.css";
import { MotionConfig } from "motion/react";
import { AppProvider } from "./state";
import { App } from "./App";

createRoot(document.getElementById("root")!).render(
  <StrictMode><MotionConfig reducedMotion="user"><AppProvider><App /></AppProvider></MotionConfig></StrictMode>,
);
