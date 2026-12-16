import { useEffect, useRef, useState } from "react";
import { get, post, postForm, simTime } from "./api";

type Persona = { id: number; name: string; lang: string; member: string | null; member_type: string | null };
type Item = {
  id: number | string;
  dir: "in" | "out";
  text: string;
  buttons?: { label: string; data: string }[][];
  at: string;
  is_button?: boolean;
};

const LANGS = [
  { id: "en", label: "EN" },
  { id: "hi", label: "हि" },
  { id: "mr", label: "म" },
];

export default function Phone({
  personas,
  userId,
  onUser,
  role,
}: {
  personas: Persona[];
  userId: number;
  onUser: (id: number) => void;
  role: string;
}) {
  const [items, setItems] = useState<Item[]>([]);
  const [text, setText] = useState("");
  const [lang, setLang] = useState("en");
  const [busy, setBusy] = useState(false);
  const scroller = useRef<HTMLDivElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const lastCount = useRef(0);

  const persona = personas.find((p) => p.id === userId);

  async function load() {
    try {
      const r = await get(`/api/sim/${userId}/messages`);
      setItems(r.items);
      setLang(r.user.lang);
    } catch {
      /* server restarting */
    }
  }

  useEffect(() => {
    lastCount.current = 0;
    load();
    const t = setInterval(load, 1200);
    return () => clearInterval(t);
  }, [userId]);

  useEffect(() => {
    if (items.length !== lastCount.current && scroller.current) {
      scroller.current.scrollTop = scroller.current.scrollHeight;
    }
    lastCount.current = items.length;
  }, [items]);

  async function send(body: { text?: string; data?: string }) {
    setBusy(true);
    try {
      await post(`/api/sim/${userId}/send`, body);
      await load();
    } finally {
      setBusy(false);
    }
  }

  async function sendPhoto(f: File) {
    const fd = new FormData();
    fd.append("file", f);
    fd.append("caption", text);
    setText("");
    setBusy(true);
    try {
      await postForm(`/api/sim/${userId}/photo`, fd);
      await load();
    } finally {
      setBusy(false);
    }
  }

  async function switchLang(l: string) {
    await post(`/api/users/${userId}/lang`, { lang: l });
    setLang(l);
  }

  const lastOutWithButtons = [...items].reverse().find((i) => i.dir === "out" && i.buttons?.length)?.id;

  return (
    <section className="phone" aria-label={`${role} phone`}>
      <div className="phone-head">
        <div className="phone-role">{role}</div>
        <select value={userId} onChange={(e) => onUser(Number(e.target.value))} aria-label="Who is using this phone">
          {personas
            .filter((p) => p.member)
            .map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
        </select>
        <div className="phone-member">{persona?.member}</div>
        <div className="lang-switch" role="group" aria-label="Language">
          {LANGS.map((l) => (
            <button key={l.id} className={lang === l.id ? "on" : ""} onClick={() => switchLang(l.id)}>
              {l.label}
            </button>
          ))}
        </div>
      </div>
      <div className="chat" ref={scroller}>
        {items.length === 0 && <p className="chat-empty">Type a part, e.g. 6205 2rs c3 urgent</p>}
        {items.map((m) => (
          <div key={m.id} className={`bubble ${m.dir} ${m.is_button ? "tap" : ""}`}>
            <div className="bubble-text">{m.text}</div>
            {m.buttons && m.buttons.length > 0 && (
              <div className={`btns ${m.id === lastOutWithButtons ? "" : "old"}`}>
                {m.buttons.map((row, i) => (
                  <div className="btn-row" key={i}>
                    {row.map((b) => (
                      <button key={b.data} disabled={busy} onClick={() => send({ data: b.data })}>
                        {b.label}
                      </button>
                    ))}
                  </div>
                ))}
              </div>
            )}
            <time>{simTime(m.at)}</time>
          </div>
        ))}
      </div>
      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          if (!text.trim()) return;
          const t = text;
          setText("");
          send({ text: t });
        }}
      >
        <button type="button" className="attach" title="Send a photo" onClick={() => fileRef.current?.click()}>
          <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
            <path
              d="M4 8h3l2-2.5h6L17 8h3v11H4z M12 17a4 4 0 1 0 0-8 4 4 0 0 0 0 8z"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.6"
            />
          </svg>
          <span className="sr">Send a photo</span>
        </button>
        <input
          ref={fileRef}
          type="file"
          accept="image/*"
          hidden
          onChange={(e) => e.target.files?.[0] && sendPhoto(e.target.files[0])}
        />
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Message" aria-label="Message" />
        <button type="submit" disabled={busy || !text.trim()}>
          Send
        </button>
      </form>
    </section>
  );
}
