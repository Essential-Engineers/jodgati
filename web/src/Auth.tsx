import { useEffect, useRef, useState, type FormEvent } from "react";
import { get, post } from "./api";
import { Bearing } from "./Icons";
import type { Session } from "./App";

type Mode = "register" | "login" | "recover";
export type Result = { actor: Session; recovery: string };
const heading = { register: "Create your account", login: "Welcome back", recover: "Recover your account" };
const action = { register: "Create account", login: "Sign in", recover: "Reset password" };
const sub = {
  register: "Set up your business in the Nagpur supplier network.",
  login: "Sign in to manage your requests and inventory.",
  recover: "Enter your work email and saved recovery code to choose a new password.",
};

export function Password({ login = false, label = "Password", name = "password" }) {
  const [visible, toggle] = useState(false);
  return <div>
    <label htmlFor={name}>{label}</label>
    <div className="password">
      <input id={name} name={name} autoComplete={login ? "current-password" : "new-password"}
        type={visible ? "text" : "password"} required minLength={login ? 1 : 15} maxLength={256} />
      <button type="button" aria-label={visible ? "Hide password" : "Show password"}
        aria-pressed={visible} onClick={() => toggle(!visible)}>
        <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="#556985" strokeWidth="1.8">
          <path d="M2 12q10-16 20 0-10 16-20 0Z"/><circle cx="12" cy="12" r="3.3"/>
          {visible && <path d="M3 3l18 18"/>}
        </svg>
      </button>
    </div>
    {!login && <small>Use at least 15 characters.</small>}
  </div>;
}

function Backup({ code, done }: { code: string; done: () => void }) {
  const [copied, setCopied] = useState("");
  return <div className="auth-form">
    <h1>Save your recovery code</h1>
    <p>Keep this one-time code in a password manager. You’ll need it if you forget your password. It won’t be shown again.</p>
    <code>{code}</code>
    <button className="quiet" onClick={async () => {
      try { await navigator.clipboard.writeText(code); setCopied("Copied"); }
      catch { setCopied("Select and copy the code above"); }
    }}>{copied || "Copy code"}</button>
    <button className="primary" onClick={done}>I’ve saved my code</button>
  </div>;
}

export default function Auth({ signedIn, backup, start = "register" }: {
  signedIn: (actor: Session, recovery?: string) => void; backup?: Result; start?: Mode;
}) {
  const [mode, setMode] = useState<Mode>(start);
  const [areas, setAreas] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [demo, setDemo] = useState<{ password: string; logins: { email: string; role: string }[] }>();
  const form = useRef<HTMLFormElement>(null);
  const register = mode === "register";
  const login = mode === "login";
  useEffect(() => {
    let active = true;
    if (register && !backup) get<string[]>("/api/auth/areas").then(rows => { if (active) setAreas(rows); })
      .catch(() => { if (active) setError("Areas could not load. Refresh to try again."); });
    return () => { active = false; };
  }, [register, backup]);
  useEffect(() => {
    get<NonNullable<typeof demo>>("/api/auth/demo-logins").then(d => {
      setDemo(d);
      setMode(m => m === "register" ? "login" : m);
    }).catch(() => setDemo(undefined));
  }, []);
  function fill(email: string) {
    const el = form.current;
    if (!el || !demo) return;
    (el.elements.namedItem("email") as HTMLInputElement).value = email;
    (el.elements.namedItem("password") as HTMLInputElement).value = demo.password;
  }
  function change(next: Mode) {
    setMode(next);
    setError("");
  }
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    const body = Object.fromEntries(new FormData(e.currentTarget));
    setBusy(true);
    setError("");
    try {
      if (login) signedIn(await post<Session>("/api/auth/login", body));
      else {
        const result = await post<Result>("/api/auth/" + mode, body);
        signedIn(result.actor, result.recovery);
      }
    } catch (e: any) { setError(e.message); }
    finally { setBusy(false); }
  }
  return <main className="auth">
    <div className="auth-photo">
      <div className="wordmark"><Bearing color="white" />Jodgati</div>
      <div className="auth-caption">
        <h2>Find the right spare.</h2>
        <p>Check nearby stock and arrange pickup with local suppliers.</p>
      </div>
    </div>
    <section className="auth-content">
      {!backup && <div className="auth-switch">
        {login ? "New to Jodgati?" : register ? "Already registered?" : "Remember your password?"}
        <button disabled={busy} className="text-link" onClick={() => change(login ? "register" : "login")}>
          {login ? "Create account" : "Sign in"}
        </button>
      </div>}
      {backup ? <Backup code={backup.recovery} done={() => signedIn(backup.actor)} /> :
        <form key={mode} ref={form} className="auth-form" onSubmit={submit}>
          <div><h1>{heading[mode]}</h1><p>{sub[mode]}</p></div>
          {login && demo && <div className="demo-logins">
            <strong>Demo accounts for judges</strong>
            <span>Synthetic data. Password for every account: <code>{demo.password}</code></span>
            <ul>{demo.logins.map(l => <li key={l.email}>
              <button type="button" className="text-link" onClick={() => fill(l.email)}>{l.email}</button>
              <small>{l.role}</small>
            </li>)}</ul>
            <small>Choose an account to fill the form, then sign in.</small>
          </div>}
          {register && <label>Full name<input name="name" autoComplete="name" required minLength={2} maxLength={80} /></label>}
          <label>Work email<input name="email" type="email" autoComplete="username" required maxLength={254} /></label>
          {mode === "recover" && <label>Recovery code<input name="recovery" autoComplete="off" required maxLength={100} /></label>}
          <Password login={login} label={mode === "recover" ? "New password" : "Password"} />
          {register && <>
            <label>Business name<input name="business" autoComplete="organization" required minLength={2} maxLength={120} /></label>
            <div className="auth-pair">
              <label>Business type<select name="business_type" defaultValue="" required>
                <option value="" disabled>Select type</option>
                <option value="factory">Factory</option><option value="dealer">Dealer</option><option value="repair">Repair shop</option>
              </select></label>
              <label>Industrial area<select name="area" defaultValue="" required>
                <option value="" disabled>Select area</option>
                {areas.map(area => <option key={area}>{area}</option>)}
              </select></label>
            </div>
          </>}
          {login && <button type="button" className="text-link" disabled={busy} onClick={() => change("recover")}>
            Forgot password?
          </button>}
          {error && <div role="alert">{error}</div>}
          <button className="primary" disabled={busy}>
            {busy ? "Please wait…" : action[mode]}
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="2"
              strokeLinecap="round" strokeLinejoin="round"><path d="M3 12h17m-7-7 7 7-7 7"/></svg>
          </button>
        </form>}
    </section>
  </main>;
}
