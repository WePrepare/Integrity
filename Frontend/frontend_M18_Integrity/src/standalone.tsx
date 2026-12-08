/**
 * M18 running alone on :5218. Same screens the platform would mount, plus the proctored preview.
 * Staff view: /integrity/review?as=admin (and ?as=student to go back).
 */

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { SEEDED_CANDIDATE_ID, ensureSession } from "@ai/core";

import { integrityRoutes } from "./routes";
// One stylesheet, on purpose: theme.css imports @ai/core/styles.css itself.
import "./ui/theme.css";

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 30_000, retry: 1, refetchOnWindowFocus: false } },
});

ensureSession({ role: "student", subject: SEEDED_CANDIDATE_ID, name: "Demo student" });

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          {integrityRoutes({ preview: true })}
          <Route path="*" element={<Navigate to="/integrity" replace />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
