import type { UiMessage } from "@/lib/types";

type MessageListProps = {
  messages: UiMessage[];
};

/** Render conversation bubbles, sources under answers and ticket badges (W2-W4). */
export default function MessageList({ messages }: MessageListProps) {
  return (
    <div className="message-list">
      {messages.map((message, index) => {
        const isAssistant = message.role === "assistant";
        const hasSources = isAssistant && message.sources.length > 0;
        const ticket = isAssistant ? message.ticket : null;

        return (
          <div
            key={index}
            className={`message-row message-row-${message.role}`}
          >
            <div className="message-column">
              <div className={`message-bubble message-bubble-${message.role}`}>
                {message.text}
              </div>

              {hasSources ? (
                <div className="message-sources">
                  <p className="sources-label">Sources</p>
                  <ul className="sources-list">
                    {message.sources.map((source, sourceIndex) => (
                      <li key={sourceIndex}>{source}</li>
                    ))}
                  </ul>
                </div>
              ) : null}

              {ticket ? (
                <p className="ticket-badge">
                  Ticket {ticket.ticket_id} · {ticket.status}
                </p>
              ) : null}
            </div>
          </div>
        );
      })}
    </div>
  );
}
