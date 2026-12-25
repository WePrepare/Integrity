/** /integrity/review. The server decides who may read the queue; this page only says so when refused. */

import { ApiError, EmptyState, ErrorNote, PageHeader, Spinner, detailOf } from "@ai/core";

import { useQueue, useResolve, useToRead } from "../api";
import { ReviewItem } from "./ReviewItem";
import { FlagsToRead } from "./FlagsToRead";

export function ReviewQueue() {
  const queue = useQueue();
  const resolve = useResolve();
  const toRead = useToRead();
  const refused = queue.error instanceof ApiError && [401, 403].includes(queue.error.status);

  return (
    <div className="mx-auto w-full max-w-3xl px-6 py-6">
      <PageHeader eyebrow="Integrity" title="Appeals to review" subtitle="Oldest first. Each decision needs a reason the student will read." />
      <div className="mt-6 space-y-4">
        {queue.isLoading && <Spinner label="Loading appeals" />}
        {refused && <EmptyState title="This page is for staff">Sign in as an administrator to review appeals.</EmptyState>}
        {queue.isError && !refused && <ErrorNote message="The appeals could not be loaded." onRetry={() => queue.refetch()} />}
        {queue.data?.length === 0 && <EmptyState title="Nothing to review">New appeals appear here.</EmptyState>}
        {queue.data?.map((item) => (
          <ReviewItem
            key={item.id}
            item={item}
            busy={resolve.isPending}
            error={resolve.isError && resolve.variables?.appealId === item.id ? detailOf(resolve.error, "Not saved.") : undefined}
            onResolve={(outcome, note) => resolve.mutate({ appealId: item.id, outcome, note })}
          />
        ))}
        {!refused && <FlagsToRead items={toRead.data} failed={toRead.isError} onRetry={() => toRead.refetch()} />}
      </div>
    </div>
  );
}
