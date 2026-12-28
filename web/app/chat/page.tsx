"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { currentRole } from "@/lib/api";
import ChatWindow from "@/components/ChatWindow";

type Session = {
  token: string;
  name: string;
};

/** Chat screen shell and auth guard (W2, W7). */
export default function ChatPage() {
  const router = useRouter();
  const [session, setSession] = useState<Session | null>(null);

  useEffect(() => {
    const token = sessionStorage.getItem("qb_token");
    if (!token || currentRole() !== "customer") {
      router.replace("/");
      return;
    }
    setSession({
      token,
      name: sessionStorage.getItem("qb_name") || "",
    });
  }, [router]);

  if (session === null) {
    return (
      <main className="chat-page">
        <p className="chat-loading">Loading chat...</p>
      </main>
    );
  }

  return <ChatWindow token={session.token} customerName={session.name} />;
}
