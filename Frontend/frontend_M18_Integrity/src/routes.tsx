/** M18 — Integrity · routes, all under /integrity. */

import { Route } from "react-router-dom";

import { CheckPage } from "./components/CheckPage";
import { IntegrityHome } from "./components/IntegrityHome";
import { RecordPage } from "./components/RecordPage";
import { ReviewQueue } from "./components/ReviewQueue";

/** `preview` adds the proctored rehearsal, for the standalone app only: in the platform a host module starts those. */
export function integrityRoutes({ preview = false }: { preview?: boolean } = {}) {
  return (
    <Route key="m18">
      <Route path="/integrity" element={<IntegrityHome preview={preview} />} />
      <Route path="/integrity/check" element={<CheckPage key="self" mode="self_assessed" />} />
      {preview && <Route path="/integrity/preview" element={<CheckPage key="proctored" mode="proctored" />} />}
      <Route path="/integrity/sessions/:sessionId" element={<RecordPage />} />
      <Route path="/integrity/review" element={<ReviewQueue />} />
    </Route>
  );
}

export const m18Routes = integrityRoutes();
