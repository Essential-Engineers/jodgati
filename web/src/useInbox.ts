import { useEffect, useState } from "react";
import { get } from "./api";

type Item = { id: number; request_id: number; part: string; qty: number };
export type Alert = Item & { emergency: boolean; can_share: boolean; area: string; deadline: string };
type Hold = Item & { buyer: string; expires: string; type: string };
type InboxData = { alerts: Alert[]; holds: Hold[] };

export default function useInbox(user?: number) {
  const [snapshot, setSnapshot] = useState<{ user: number; data: InboxData }>();
  const [error, setError] = useState("");
  const [revision, refresh] = useState(0);
  const data = snapshot?.user === user ? snapshot?.data : undefined;
  const count = (data?.alerts.length || 0) + (data?.holds.length || 0);

  useEffect(() => {
    if (!user) { setSnapshot(undefined); setError(""); return; }
    let active = true;
    let pending = false;
    async function load(id: number) {
      if (pending) return;
      pending = true;
      try {
        const result = await get<InboxData>("/api/inbox?user_id=" + id);
        if (active) { setSnapshot({ user: id, data: result }); setError(""); }
      } catch {
        if (active) setError("Inbox updates paused. Retrying…");
      } finally { pending = false; }
    }
    const sync = () => load(user);
    sync();
    const timer = window.setInterval(sync, 3000);
    window.addEventListener("focus", sync);
    return () => {
      active = false;
      window.clearInterval(timer);
      window.removeEventListener("focus", sync);
    };
  }, [user, revision]);

  useEffect(() => {
    const title = document.title;
    if (count) document.title = "(" + count + ") Supplier inbox · Jodgati";
    return () => { document.title = title; };
  }, [count]);
  return { data, count, error, reload: () => refresh(n => n + 1) };
}
