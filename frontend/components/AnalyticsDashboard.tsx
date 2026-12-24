import { Clock, Gauge, Zap } from "lucide-react";

interface AnalyticsDashboardProps {
  ttftMs: number;
  totalMs: number;
  scores: number[]; // the sources' reranker scores, from 0 to 1
}

/** Under each complete answer: the two waiting times, measured in the browser, and the sources' average score. */
export function AnalyticsDashboard({ ttftMs, totalMs, scores }: AnalyticsDashboardProps) {
  const average = Math.round((100 * scores.reduce((sum, score) => sum + score, 0)) / scores.length);

  return (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-xs text-slate-500">
      <span className="flex items-center gap-1.5" title="Time to first token: from the question to the first word">
        <Zap className="h-4 w-4 text-blue-600" />
        TTFT <strong className="text-slate-800">{ttftMs} ms</strong>
      </span>
      <span className="flex items-center gap-1.5" title="From the question to the end of the answer">
        <Clock className="h-4 w-4 text-blue-600" />
        Total <strong className="text-slate-800">{totalMs} ms</strong>
      </span>
      {/* One colour, no good or bad: one page often holds the whole answer, so a right answer can have a low average */}
      {scores.length > 0 && (
        <span className="flex items-center gap-1.5" title="Average reranker score of these sources">
          <Gauge className="h-4 w-4 text-blue-600" />
          Average source score
          <span className="h-2 w-24 overflow-hidden rounded-full bg-slate-200">
            <span className="block h-full bg-blue-600" style={{ width: `${average}%` }} />
          </span>
          <strong className="text-slate-800">{average}%</strong>
        </span>
      )}
    </div>
  );
}
