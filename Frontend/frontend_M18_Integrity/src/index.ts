/**
 * M18 — Integrity · public surface. Anything not exported here is private to this module.
 *
 * A host module wraps its own screen in `IntegritySession`; the platform mounts `m18Routes` (/integrity).
 */

export { IntegritySession, type Ended } from "./components/IntegritySession";
export { integrityRoutes, m18Routes } from "./routes";
export type { Mode } from "./types";
