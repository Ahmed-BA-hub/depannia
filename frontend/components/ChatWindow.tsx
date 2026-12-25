"use client"; // it keeps state and answers clicks, so it must run in the browser, with everything it imports

import { Send, Square } from "lucide-react";
import { useState } from "react";
import { ExchangeView } from "@/components/ExchangeView";
import { SourceDrawer } from "@/components/SourceDrawer";
import { useChatStream, type Citation } from "@/hooks/useChatStream";

export function ChatWindow() {
  const { exchanges, status, send, stop } = useChatStream();
  const [question, setQuestion] = useState("");
  const [selected, setSelected] = useState<Citation | null>(null); // the source open in the drawer

  function submit(event: React.FormEvent) {
    event.preventDefault(); // the browser would reload the page
    if (status || !question.trim()) return; // one answer at a time
    send(question);
    setQuestion("");
  }

  return (
    <div className="flex h-screen flex-col">
      <header className="border-b border-slate-200 bg-white px-6 py-3 shadow-sm">
        <h1 className="text-lg font-bold">DépannIA</h1>
        <p className="text-xs text-slate-500">Answers from 13 official appliance manuals, with the page of each source</p>
      </header>

      {/* flex-col-reverse: the list starts from the bottom, so it follows the answer, unless the user scrolls up */}
      <main className="flex flex-1 flex-col-reverse overflow-y-auto">
        <div className="mx-auto mb-auto w-full max-w-4xl space-y-8 p-6">
          {exchanges.length === 0 && (
            <p className="py-20 text-center text-slate-500">
              Ask a question about your appliance, with its brand and model.
              <br />
              Example: How do I activate the child lock on my Beko BFLB1010W washing machine?
            </p>
          )}
          {exchanges.map((exchange, i) => (
            <ExchangeView
              key={i}
              exchange={exchange}
              status={i === exchanges.length - 1 ? status : ""}
              onOpen={setSelected}
            />
          ))}
        </div>
      </main>

      <footer className="border-t border-slate-200 bg-white p-4">
        <form onSubmit={submit} className="mx-auto flex max-w-4xl gap-3">
          <input
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            minLength={3} // the API's limits (QueryRequest)
            maxLength={1000}
            autoFocus
            aria-label="Your question"
            placeholder="How do I clean the drain pump filter of my LG F4V309WNW washing machine?"
            className="flex-1 rounded-xl border border-slate-300 px-4 py-3 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-100"
          />
          {status ? (
            <button
              key="stop" // a separate button: otherwise, React turns it into Send during the click, which submits the form
              type="button"
              onClick={stop}
              className="flex items-center gap-2 rounded-xl bg-rose-600 px-5 font-semibold text-white hover:bg-rose-700"
            >
              <Square className="h-4 w-4 fill-white" />
              Stop
            </button>
          ) : (
            <button
              disabled={!question.trim()}
              className="flex items-center gap-2 rounded-xl bg-blue-600 px-5 font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
            >
              <Send className="h-4 w-4" />
              Send
            </button>
          )}
        </form>
      </footer>

      {selected && (
        <SourceDrawer
          citation={selected}
          answer={exchanges.find((exchange) => exchange.citations.includes(selected))!.answer} // it may still be growing
          onClose={() => setSelected(null)}
        />
      )}
    </div>
  );
}
