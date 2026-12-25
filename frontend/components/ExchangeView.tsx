import { Loader2 } from "lucide-react";
import { memo } from "react";
import { AnalyticsDashboard } from "@/components/AnalyticsDashboard";
import { Feedback } from "@/components/Feedback";
import type { Citation, Exchange } from "@/hooks/useChatStream";

interface ExchangeViewProps {
  exchange: Exchange;
  status: string; // what the API is doing for this question; "" once the answer is over
  onOpen: (citation: Citation) => void;
}

/** One question and its answer. memo: React skips the earlier exchanges while the last one is being written. */
export const ExchangeView = memo(function ExchangeView({ exchange, status, onOpen }: ExchangeViewProps) {
  const { question, answer, citations, ttftMs, totalMs, messageId, stopped, error } = exchange;

  // split() puts the text at the even places and the "[1]" or "[1, 3]" at the odd ones: each number becomes a badge.
  // The API already removed the numbers that are not sources; if one came anyway, it would stay plain text.
  const answerWithBadges = answer.split(/(\[\d+(?:, ?\d+)*\])/).map((part, i) =>
    i % 2 === 0
      ? part
      : part.match(/\d+/g)?.map((n, j) => {
          const citation = citations[Number(n) - 1];
          if (!citation) return `[${n}]`;
          return (
            <button
              key={j}
              onClick={() => onOpen(citation)}
              title={`Open the source: ${citation.appliance}, page ${citation.page}`}
              className="mx-0.5 rounded-md bg-blue-100 px-1.5 text-xs font-semibold text-blue-700 transition hover:bg-blue-600 hover:text-white"
            >
              [{n}]
            </button>
          );
        }),
  );

  return (
    <article className="space-y-3">
      <p className="ml-auto w-fit max-w-[85%] whitespace-pre-wrap rounded-2xl bg-blue-600 px-5 py-3 text-white shadow-sm">
        {question}
      </p>

      <div className="w-fit max-w-[95%] space-y-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        {status && !answer && (
          <p className="flex items-center gap-2 text-sm text-blue-700">
            <Loader2 className="h-4 w-4 animate-spin" />
            {status}
          </p>
        )}

        {answer && (
          <p className="whitespace-pre-wrap leading-relaxed">
            {answerWithBadges}
            {status && <span className="ml-1 inline-block h-4 w-2 animate-pulse bg-blue-600 align-middle" />}
          </p>
        )}

        {stopped && <p className="text-sm italic text-slate-500">Stopped: this answer is not complete.</p>}
        {error && <p className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</p>}

        {citations.length > 0 && (
          <div className="flex flex-wrap gap-2 border-t border-slate-100 pt-3 text-xs">
            {citations.map((citation, i) => (
              <button
                key={citation.chunk_id}
                onClick={() => onOpen(citation)}
                className="rounded-lg border border-blue-200 bg-blue-50 px-2.5 py-1 text-blue-800 transition hover:bg-blue-100"
              >
                <strong>[{i + 1}]</strong> {citation.appliance}, page {citation.page} · {Math.round(citation.score * 100)}%
              </button>
            ))}
          </div>
        )}

        {ttftMs !== undefined && totalMs !== undefined && (
          <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-xs text-slate-500">
            <AnalyticsDashboard ttftMs={ttftMs} totalMs={totalMs} scores={citations.map((citation) => citation.score)} />
            {messageId && <Feedback messageId={messageId} />}
          </div>
        )}
      </div>
    </article>
  );
});
