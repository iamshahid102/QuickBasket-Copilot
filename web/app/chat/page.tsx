"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

/** Minimal authenticated shell; the full chat is built in Task 4. */
export default function ChatPage() {
  const router = useRouter();
  const [name, setName] = useState<string | null>(null);

  useEffect(() => {
    const token = sessionStorage.getItem("qb_token");
    if (!token) {
      router.replace("/");
      return;
    }
    setName(sessionStorage.getItem("qb_name") || "");
  }, [router]);

  if (name === null) {
    return (
      <main className="chat-placeholder">
        <p>Loading chat...</p>
      </main>
    );
  }

  return (
    <main className="chat-placeholder">
      <h1>QuickBasket Support</h1>
      <p>Welcome{name ? `, ${name}` : ""}!</p>
    </main>
  );
}
