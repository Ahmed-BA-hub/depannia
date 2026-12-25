import { ThumbsDown, ThumbsUp } from "lucide-react";
import { useState } from "react";
import { API_URL } from "@/hooks/useChatStream";

/** "Was this helpful?": one click saves the user's opinion in PostgreSQL; clicking the other thumb replaces it. */
export function Feedback({ messageId }: { messageId: number }) {
  const [saved, setSaved] = useState<boolean>(); // the thumb the API has saved; none at first

  async function vote(helpful: boolean) {
    const response = await fetch(`${API_URL}/api/v1/feedback`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message_id: messageId, helpful }),
    }).catch(() => null); // the API is off: the thumb stays grey
    if (response?.ok) setSaved(helpful);
  }

  return (
    <span className="flex items-center gap-1">
      {/* The same width for both texts: otherwise the thumbs move, and the second click of a double-click hits the other one */}
      <span className="min-w-24 text-right">{saved === undefined ? "Was this helpful?" : "Thank you"}</span>
      {[true, false].map((helpful) => {
        const Thumb = helpful ? ThumbsUp : ThumbsDown;
        return (
          <button
            key={String(helpful)}
            onClick={() => vote(helpful)}
            aria-label={helpful ? "Helpful" : "Not helpful"}
            aria-pressed={saved === helpful}
            className={`rounded-lg p-1.5 hover:bg-blue-100 ${saved === helpful ? "bg-blue-100 text-blue-700" : ""}`}
          >
            <Thumb className="h-4 w-4" />
          </button>
        );
      })}
    </span>
  );
}
