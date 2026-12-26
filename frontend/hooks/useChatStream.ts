import { fetchEventSource } from "@microsoft/fetch-event-source";
import { useRef, useState } from "react";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

/** One excerpt of a manual (CitationDTO in app/schemas/chat.py) */
export interface Citation {
  chunk_id: string;
  document_id: string;
  appliance: string;
  page: number;
  section: string;
  score: number; // the reranker's, from 0 to 1
  content: string;
}

/** One event of the stream (StreamChunkDTO in app/schemas/chat.py): its type tells TypeScript which fields it has */
type StreamEvent =
  | { type: "status"; message: string; session_id?: string }
  | { type: "sources"; citations: Citation[] }
  | { type: "token"; content: string }
  | { type: "done"; message_id?: number }
  | { type: "error"; message: string };

/** One question and its answer, like a row of the table chat_messages */
export interface Exchange {
  question: string;
  answer: string;
  citations: Citation[];
  ttftMs?: number; // question sent -> first token received, measured here, in the browser
  totalMs?: number; // question sent -> done, only for a complete answer
  messageId?: number; // the answer's row in PostgreSQL; none if it could not be saved
  stopped?: boolean;
  error?: string;
}

export function useChatStream() {
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [status, setStatus] = useState(""); // what the API is doing; "" when no answer is on its way
  // Refs: values kept from one render to the next, whose changes don't render anything
  const buffer = useRef(""); // the answer so far: tokens arrive here first
  const frame = useRef(0); // the screen refresh that will show the buffer; 0 when none is planned
  const sessionId = useRef<string>(); // none for the first question, then the one the API gave us
  const controller = useRef<AbortController>();

  /** Changes the last exchange, the one being answered. The others stay the same objects, so React skips them (memo). */
  const update = (changes: Partial<Exchange>) =>
    setExchanges((all) => [...all.slice(0, -1), { ...all[all.length - 1], ...changes }]);

  const showBuffer = () => {
    frame.current = 0;
    update({ answer: buffer.current });
  };

  async function send(prompt: string) {
    const start = performance.now();
    const elapsed = () => Math.round(performance.now() - start);
    let finished = false;
    controller.current = new AbortController();
    const { signal } = controller.current;
    buffer.current = "";
    setExchanges((all) => [...all, { question: prompt, answer: "", citations: [] }]);
    setStatus("Connecting to the API...");

    try {
      await fetchEventSource(`${API_URL}/api/v1/chat/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt, session_id: sessionId.current }), // JSON leaves an undefined field out
        signal,
        openWhenHidden: true, // otherwise, changing tabs cuts the answer, and coming back asks the question again
        async onopen(response) {
          if (response.status === 422) throw new Error("Please write a question of 3 to 1,000 characters."); // "hi", for example
          if (!response.ok) throw new Error(`The API refused the question (HTTP ${response.status}).`);
        },
        onmessage({ data }) {
          if (!data) return; // the API's ping, every 15 s
          const event: StreamEvent = JSON.parse(data);
          if (event.type === "status") {
            setStatus(event.message);
            sessionId.current = event.session_id ?? sessionId.current;
          } else if (event.type === "sources") {
            update({ citations: event.citations });
          } else if (event.type === "token") {
            if (!buffer.current) update({ ttftMs: elapsed() });
            buffer.current += event.content;
            // However many tokens arrive between two refreshes of the screen, React renders once
            if (!frame.current) frame.current = requestAnimationFrame(showBuffer);
          } else if (event.type === "done") {
            finished = true;
            update({ totalMs: elapsed(), messageId: event.message_id });
          } else {
            throw new Error(event.message);
          }
        },
        onerror(error) {
          throw error; // otherwise, the library sends the question again every second
        },
      });
      if (signal.aborted) update({ stopped: true }); // Stop is not an error: the library just returns
      else if (!finished) update({ error: "The API stopped before the end of the answer." }); // no "done" event
    } catch (error) {
      const offline = error instanceof TypeError; // what fetch throws when the API is off or the connection breaks
      update({ error: offline ? `No connection to the API (${API_URL}). Is it running?` : (error as Error).message });
    } finally {
      cancelAnimationFrame(frame.current);
      showBuffer(); // the last tokens
      setStatus("");
    }
  }

  return { exchanges, status, send, stop: () => controller.current?.abort() };
}
