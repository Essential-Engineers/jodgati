// Jodgati Capture: rule-enforced photos and stock work. Chat stays in the messaging app.
import { StatusBar } from "expo-status-bar";
import { useEffect, useState } from "react";
import { FlatList, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import CaptureScreen from "./src/CaptureScreen";
import Review from "./src/Review";
import { C } from "./src/theme";
import { AuthError, flush, getJSON, Lang, loadSettings, Mode, readOutbox, saveSettings, Settings, signIn, t } from "./src/lib";

type Screen = { name: "setup" } | { name: "home" } | { name: "capture"; mode: Mode } | { name: "review"; mode: Mode; result: any } | { name: "stores" };

export default function App() {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [screen, setScreen] = useState<Screen>({ name: "setup" });
  const [pending, setPending] = useState(0);
  const [signedOut, setSignedOut] = useState(false);

  // An expired session keeps the queued photos and the server address; only the token goes.
  async function signOut() {
    if (!settings) return;
    const s = { ...settings, token: undefined };
    await saveSettings(s);
    setSettings(s);
    setSignedOut(true);
    setScreen({ name: "setup" });
  }

  useEffect(() => {
    loadSettings().then((s) => {
      if (s) {
        setSettings(s);
        setScreen({ name: "home" });
      }
    });
  }, []);

  // retry queued uploads every 10 s (CA-6)
  useEffect(() => {
    if (!settings) return;
    if (screen.name === "setup") return;
    const tick = async () => {
      let done;
      try {
        done = await flush(settings);
      } catch (e) {
        if (e instanceof AuthError) signOut();
        return;
      }
      setPending((await readOutbox()).length);
      if (done.length && screen.name === "home") {
        const last = done[done.length - 1];
        setScreen({ name: "review", mode: last.item.mode, result: last.result });
      }
    };
    tick();
    const id = setInterval(tick, 10000);
    return () => clearInterval(id);
  }, [settings, screen.name]);

  if (screen.name === "setup" || !settings) {
    return (
      <Setup
        initial={settings}
        signedOut={signedOut}
        onSave={async (s) => {
          await saveSettings(s);
          setSettings(s);
          setSignedOut(false);
          setScreen({ name: "home" });
        }}
      />
    );
  }
  if (screen.name === "capture") {
    return (
      <CaptureScreen
        mode={screen.mode}
        settings={settings}
        onBack={() => setScreen({ name: "home" })}
        onDone={(result, mode) => setScreen({ name: "review", mode, result })}
        onSignedOut={signOut}
      />
    );
  }
  if (screen.name === "review") {
    return (
      <Review
        mode={screen.mode}
        result={screen.result}
        settings={settings}
        onRetake={() => setScreen({ name: "capture", mode: screen.mode })}
        onHome={() => setScreen({ name: "home" })}
        onSignedOut={signOut}
      />
    );
  }
  if (screen.name === "stores") return <Stores settings={settings} onBack={() => setScreen({ name: "home" })} onSignedOut={signOut} />;

  const L = settings.lang;
  return (
    <ScrollView style={styles.wrap} contentContainerStyle={styles.home}>
      <StatusBar style="dark" />
      <Pressable onPress={() => setScreen({ name: "setup" })}>
        <Text style={styles.brand}>Jodgati</Text>
        <Text style={styles.soft}>{settings.name}</Text>
      </Pressable>
      {(["measure", "markings", "register"] as Mode[]).map((m) => (
        <Pressable key={m} style={styles.tile} onPress={() => setScreen({ name: "capture", mode: m })}>
          <Text style={styles.tileTitle}>{t(L, m)}</Text>
          <Text style={styles.soft}>{t(L, `${m}_sub`)}</Text>
        </Pressable>
      ))}
      <Pressable style={[styles.tile, styles.tileQuiet]} onPress={() => setScreen({ name: "stores" })}>
        <Text style={styles.tileTitle}>{t(L, "stores")}</Text>
      </Pressable>
      {pending > 0 && (
        <Text style={styles.pending}>
          {pending} {t(L, "waiting")}
        </Text>
      )}
    </ScrollView>
  );
}

function Setup({ initial, signedOut, onSave }: { initial: Settings | null; signedOut: boolean; onSave: (s: Settings) => void }) {
  const [server, setServer] = useState(initial?.server ?? "http://127.0.0.1:8765");
  const [lang, setLang] = useState<Lang>(initial?.lang ?? "hi");
  // null until the server answers: the accounts app asks for a sign-in, the local demo lists personas
  const [demo, setDemo] = useState<boolean | null>(null);
  const [users, setUsers] = useState<any[]>([]);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<string | null>(signedOut ? t(lang, "signed_out") : null);

  async function connect() {
    setErr(null);
    const base = server.trim().replace(/\/+$/, "");
    setServer(base);
    try {
      const health = await getJSON({ server: base }, "/api/health");
      setDemo(!!health.demo);
      if (health.demo) setUsers((await getJSON({ server: base }, "/api/sim/personas")).filter((u: any) => u.member_id));
    } catch (e: any) {
      setErr(`Could not reach ${base} (${e.message}). With a USB cable, run: adb reverse tcp:PORT tcp:PORT`);
    }
  }

  async function login() {
    setErr(null);
    try {
      const a = await signIn(server, email, password);
      setPassword("");
      onSave({ server, token: a.token, userId: a.user_id, memberId: a.member_id, name: `${a.name}, ${a.business}`, lang });
    } catch (e: any) {
      setErr(e.message);
    }
  }

  return (
    <ScrollView style={styles.wrap} contentContainerStyle={styles.home} keyboardShouldPersistTaps="handled">
      <Text style={styles.brand}>{t(lang, "setup_title")}</Text>
      <View style={styles.langRow}>
        {(["en", "hi", "mr"] as Lang[]).map((l) => (
          <Pressable key={l} style={[styles.chip, lang === l && styles.chipOn]} onPress={() => setLang(l)}>
            <Text style={[styles.chipText, lang === l && { color: "#fff" }]}>{{ en: "English", hi: "हिन्दी", mr: "मराठी" }[l]}</Text>
          </Pressable>
        ))}
      </View>
      <Text style={styles.soft}>{t(lang, "server")}</Text>
      <TextInput
        style={styles.input}
        value={server}
        onChangeText={(v) => {
          setServer(v);
          setDemo(null);
        }}
        autoCapitalize="none"
        keyboardType="url"
      />
      {demo === null && (
        <Pressable style={styles.btn} onPress={connect}>
          <Text style={styles.btnText}>{t(lang, "connect")}</Text>
        </Pressable>
      )}
      {err && <Text style={styles.err}>{err}</Text>}
      {demo === false && (
        <>
          <Text style={styles.soft}>{t(lang, "email")}</Text>
          <TextInput style={styles.input} value={email} onChangeText={setEmail} autoCapitalize="none"
            autoComplete="email" keyboardType="email-address" />
          <Text style={styles.soft}>{t(lang, "passphrase")}</Text>
          <TextInput style={styles.input} value={password} onChangeText={setPassword} secureTextEntry
            autoCapitalize="none" autoComplete="current-password" onSubmitEditing={login} />
          <Pressable style={styles.btn} onPress={login}>
            <Text style={styles.btnText}>{t(lang, "sign_in")}</Text>
          </Pressable>
        </>
      )}
      {demo && users.length > 0 && <Text style={styles.soft}>{t(lang, "who")}</Text>}
      {demo &&
        users.map((u) => (
          <Pressable
            key={u.id}
            style={styles.tile}
            onPress={() => onSave({ server, userId: u.id, memberId: u.member_id, name: `${u.name}, ${u.member}`, lang })}
          >
            <Text style={styles.tileTitle}>{u.name}</Text>
            <Text style={styles.soft}>{u.member}</Text>
          </Pressable>
        ))}
    </ScrollView>
  );
}

function Stores({ settings, onBack, onSignedOut }: { settings: Settings; onBack: () => void; onSignedOut: () => void }) {
  const L = settings.lang;
  const [q, setQ] = useState("");
  const [lines, setLines] = useState<any[]>([]);
  useEffect(() => {
    getJSON(settings, `/api/stock?member_id=${settings.memberId}&lang=${L}&q=${encodeURIComponent(q)}`)
      .then((r) => setLines(r.lines))
      .catch((e) => (e instanceof AuthError ? onSignedOut() : setLines([])));
  }, [q]);
  return (
    <View style={[styles.wrap, { paddingTop: 44 }]}>
      <View style={{ paddingHorizontal: 16, gap: 8 }}>
        <Pressable onPress={onBack}>
          <Text style={styles.link}>{t(L, "back")}</Text>
        </Pressable>
        <Text style={styles.brand}>{t(L, "stores")}</Text>
        <TextInput style={styles.input} placeholder={t(L, "search")} value={q} onChangeText={setQ} />
      </View>
      <FlatList
        data={lines}
        keyExtractor={(l) => String(l.id)}
        contentContainerStyle={{ padding: 16, gap: 6 }}
        renderItem={({ item }) => (
          <View style={[styles.line, item.stale && { opacity: 0.7 }]}>
            <Text style={styles.lineName}>{item.label}</Text>
            <Text style={styles.lineQty}>x{item.qty}</Text>
            <Text style={styles.soft}>
              {item.days_since} {t(L, "days")}
              {item.stale ? `, ${t(L, "may_have")}` : ""}
            </Text>
          </View>
        )}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { flex: 1, backgroundColor: C.steel },
  home: { padding: 16, paddingTop: 56, gap: 12 },
  brand: { fontSize: 26, fontWeight: "700", color: C.ink },
  soft: { color: C.inkSoft, fontSize: 14 },
  tile: { backgroundColor: C.panel, padding: 18, borderRadius: 10, borderLeftWidth: 5, borderLeftColor: C.enamel },
  tileQuiet: { borderLeftColor: C.amber },
  tileTitle: { fontSize: 19, fontWeight: "600", color: C.ink },
  pending: { backgroundColor: C.amberSoft, padding: 10, borderRadius: 6, color: C.ink },
  langRow: { flexDirection: "row", gap: 8 },
  chip: { borderWidth: 1, borderColor: C.rule, borderRadius: 18, paddingHorizontal: 14, paddingVertical: 8, backgroundColor: "#fff" },
  chipOn: { backgroundColor: C.ink, borderColor: C.ink },
  chipText: { fontSize: 15, color: C.ink },
  input: { backgroundColor: "#fff", borderWidth: 1, borderColor: C.rule, borderRadius: 8, padding: 12, fontSize: 16 },
  btn: { backgroundColor: C.enamel, padding: 14, borderRadius: 8, alignItems: "center" },
  btnText: { color: "#fff", fontSize: 16, fontWeight: "500" },
  err: { color: "#fff", backgroundColor: C.alarm, padding: 10, borderRadius: 6 },
  link: { color: C.enamel, fontSize: 16 },
  line: { backgroundColor: C.panel, padding: 12, borderRadius: 8, flexDirection: "row", flexWrap: "wrap", alignItems: "baseline", gap: 8 },
  lineName: { fontSize: 16, color: C.ink, flexShrink: 1 },
  lineQty: { fontSize: 16, fontWeight: "600", color: C.enamel },
});
