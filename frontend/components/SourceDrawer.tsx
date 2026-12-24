import { Check, Copy, FileText, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { Citation } from "@/hooks/useChatStream";

interface SourceDrawerProps {
  citation: Citation;
  onClose: () => void;
}

/** The panel that slides in from the right and shows the exact text of one source, with its reranker score. */
export function SourceDrawer({ citation, onClose }: SourceDrawerProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [copied, setCopied] = useState(false);

  // <dialog> is the browser's own window: it darkens the page behind it and closes with Escape
  useEffect(() => dialog.current?.showModal(), []);

  async function copy() {
    const reference = `${citation.appliance}, page ${citation.page}, ${citation.section} (${citation.document_id})`;
    await navigator.clipboard.writeText(`${reference}\n\n${citation.content}`);
    setCopied(true);
  }

  const facts = [
    ["Document", citation.document_id],
    ["Page", citation.page],
    ["Section", citation.section],
    ["Reranker score", `${Math.round(citation.score * 100)}%`],
  ];

  return (
    <dialog
      ref={dialog}
      onClose={onClose}
      closedby="any" // the browser also closes it on a click beside the panel
      className="m-0 ml-auto h-screen max-h-none w-full max-w-lg animate-slide-in shadow-2xl backdrop:bg-slate-900/40"
    >
      <div className="flex h-full flex-col">
        <header className="flex items-center gap-2 border-b border-slate-200 bg-slate-50 px-6 py-4">
          <FileText className="h-5 w-5 text-blue-600" />
          <h2 className="font-semibold">{citation.appliance}</h2>
          <button
            onClick={() => dialog.current?.close()} // like Escape: the browser gives the focus back to the badge
            aria-label="Close"
            className="ml-auto rounded-lg p-1.5 text-slate-500 hover:bg-slate-200"
          >
            <X className="h-5 w-5" />
          </button>
        </header>

        <div className="flex-1 space-y-4 overflow-y-auto p-6 text-sm">
          <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2">
            {facts.map(([name, value]) => (
              <div key={name} className="contents">
                <dt className="text-slate-500">{name}</dt>
                <dd className="font-medium">{value}</dd>
              </div>
            ))}
          </dl>
          <p className="whitespace-pre-wrap rounded-xl border border-slate-200 bg-slate-50 p-4 font-mono text-xs leading-relaxed">
            {citation.content}
          </p>
        </div>

        <footer className="border-t border-slate-200 p-4">
          <button
            onClick={copy}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-blue-600 py-2.5 text-sm font-medium text-white hover:bg-blue-700"
          >
            {copied ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
            {copied ? "Copied" : "Copy the excerpt and its reference"}
          </button>
        </footer>
      </div>
    </dialog>
  );
}
