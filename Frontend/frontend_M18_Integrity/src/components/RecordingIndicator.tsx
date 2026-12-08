/** FR-18.3: always on screen during a proctored session. A red dot and the word, never a subtle icon. */

export function RecordingIndicator({ pasteWatched }: { pasteWatched: boolean }) {
  return (
    <div role="status" className="sticky top-0 z-50 flex items-center gap-2 border-b border-line bg-surface px-4 py-2 text-sm text-ink">
      <span aria-hidden className="h-3 w-3 rounded-full bg-red-600" />
      <strong>Recording</strong>
      <span className="text-ink-soft">
        {pasteWatched ? "window focus and pasted code only" : "window focus only"}. No camera, no microphone.
      </span>
    </div>
  );
}
