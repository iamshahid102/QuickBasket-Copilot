import type { UiMessage } from "@/lib/types";

type MessageListProps = {
  messages: UiMessage[];
};

/** Render the conversation as plain-text user and assistant bubbles (W2). */
export default function MessageList({ messages }: MessageListProps) {
  return (
    <div className="message-list">
      {messages.map((message, index) => (
        <div
          key={index}
          className={`message-row message-row-${message.role}`}
        >
          <div className={`message-bubble message-bubble-${message.role}`}>
            {message.text}
          </div>
        </div>
      ))}
    </div>
  );
}
