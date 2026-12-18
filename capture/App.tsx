// Jodgati Capture: rule-enforced photos and stock work. Chat stays in the messaging app.
import { StatusBar } from "expo-status-bar";
import { useEffect, useState } from "react";
import { FlatList, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import CaptureScreen from "./src/CaptureScreen";
import Review from "./src/Review";
import { C, NUM } from "./src/theme";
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
      <View style={styles.head}>
        <Text style={styles.brand}>Jodgati</Text>
        <Pressable onPress={() => setScreen({ name: "setup" })} hitSlop={10}>
          <Text style={styles.link}>{t(L, "switch")}</Text>
        </Pressable>
      </View>
      <Text style={styles.who}>{settings.name}</Text>
      {pending > 0 && (
        <View style={styles.pending}>
          <Text style={styles.pendingText}>
            {pending} {t(L, "waiting")}
          </Text>
        </View>
      )}
      <Text style={styles.section}>{t(L, "photos")}</Text>
      <View style={styles.list}>
        {(["markings", "measure", "register"] as Mode[]).map((m) => (
          <Pressable key={m} style={({ pressed }) => [styles.item, pressed && styles.itemOn]} onPress={() => setScreen({ name: "capture", mode: m })}>
            <View style={{ flex: 1 }}>
              <Text style={styles.itemTitle}>{t(L, m)}</Text>
              <Text style={styles.itemSub}>{t(L, `${m}_sub`)}</Text>
            </View>
            <Text style={styles.chev}>›</Text>
          </Pressable>
        ))}
      </View>
      <Text style={styles.section}>{t(L, "stock")}</Text>
      <View style={styles.list}>
        <Pressable style={({ pressed }) => [styles.item, pressed && styles.itemOn]} onPress={() => setScreen({ name: "stores" })}>
          <View style={{ flex: 1 }}>
            <Text style={styles.itemTitle}>{t(L, "stores")}</Text>
            <Text style={styles.itemSub}>{t(L, "stores_sub")}</Text>
          </View>
          <Text style={styles.chev}>›</Text>
        </Pressable>
      </View>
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
      <Text style={styles.who}>{t(lang, "setup_sub")}</Text>
      <View style={styles.langRow}>
        {(["en", "hi", "mr"] as Lang[]).map((l) => (
          <Pressable key={l} style={[styles.chip, lang === l && styles.chipOn]} onPress={() => setLang(l)}>
            <Text style={[styles.chipText, lang === l && styles.chipTextOn]}>{{ en: "English", hi: "हिन्दी", mr: "मराठी" }[l]}</Text>
          </Pressable>
        ))}
      </View>
      <Text style={styles.label}>{t(lang, "server")}</Text>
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
          <Text style={styles.label}>{t(lang, "email")}</Text>
          <TextInput style={styles.input} value={email} onChangeText={setEmail} autoCapitalize="none"
            autoComplete="email" keyboardType="email-address" />
          <Text style={styles.label}>{t(lang, "passphrase")}</Text>
          <TextInput style={styles.input} value={password} onChangeText={setPassword} secureTextEntry
            autoCapitalize="none" autoComplete="current-password" onSubmitEditing={login} />
          <Pressable style={styles.btn} onPress={login}>
            <Text style={styles.btnText}>{t(lang, "sign_in")}</Text>
          </Pressable>
        </>
      )}
      {demo && users.length > 0 && <Text style={styles.section}>{t(lang, "who")}</Text>}
      {demo &&
        users.map((u) => (
          <Pressable
            key={u.id}
            style={({ pressed }) => [styles.item, styles.itemBox, pressed && styles.itemOn]}
            onPress={() => onSave({ server, userId: u.id, memberId: u.member_id, name: `${u.name}, ${u.member}`, lang })}
          >
            <View style={{ flex: 1 }}>
              <Text style={styles.itemTitle}>{u.name}</Text>
              <Text style={styles.itemSub}>{u.member}</Text>
            </View>
            <Text style={styles.chev}>›</Text>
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
    <View style={[styles.wrap, { paddingTop: 52 }]}>
      <View style={{ paddingHorizontal: 20, gap: 12 }}>
        <Pressable onPress={onBack} hitSlop={10}>
          <Text style={styles.link}>‹ {t(L, "back")}</Text>
        </Pressable>
        <Text style={styles.brand}>{t(L, "stores")}</Text>
        <TextInput style={styles.input} placeholder={t(L, "search")} placeholderTextColor={C.inkFaint} value={q} onChangeText={setQ} />
        <View style={styles.tableHead}>
          <Text style={styles.th}>{t(L, "part")}</Text>
          <Text style={styles.th}>{t(L, "qty")}</Text>
        </View>
      </View>
      <FlatList
        data={lines}
        keyExtractor={(l) => String(l.id)}
        contentContainerStyle={{ paddingHorizontal: 20, paddingBottom: 32 }}
        ListEmptyComponent={<Text style={[styles.itemSub, { paddingVertical: 18 }]}>{t(L, "no_stock")}</Text>}
        renderItem={({ item }) => (
          <View style={styles.line}>
            <View style={{ flex: 1 }}>
              <Text style={styles.lineName}>{item.label}</Text>
              <Text style={[styles.itemSub, item.stale && { color: C.ochre }]}>
                {item.days_since} {t(L, "days")}
                {item.stale ? `, ${t(L, "may_have")}` : ""}
              </Text>
            </View>
            <Text style={[styles.lineQty, NUM]}>{item.qty}</Text>
          </View>
        )}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { flex: 1, backgroundColor: C.sheet },
  home: { paddingHorizontal: 20, paddingTop: 56, paddingBottom: 40, gap: 14 },
  head: { flexDirection: "row", alignItems: "baseline", justifyContent: "space-between" },
  brand: { fontSize: 28, fontWeight: "600", color: C.ink, letterSpacing: -0.3 },
  who: { color: C.inkSoft, fontSize: 15, marginTop: -6, paddingBottom: 14, borderBottomWidth: 1, borderBottomColor: C.ink },
  section: { marginTop: 10, fontSize: 13, color: C.inkFaint },
  list: { borderTopWidth: 1, borderTopColor: C.rule },
  item: { flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 16, borderBottomWidth: 1, borderBottomColor: C.rule },
  itemBox: { paddingHorizontal: 14, backgroundColor: C.panel, borderWidth: 1, borderColor: C.rule },
  itemOn: { backgroundColor: C.steelSoft },
  itemTitle: { fontSize: 18, fontWeight: "500", color: C.ink },
  itemSub: { fontSize: 14, color: C.inkFaint, marginTop: 3 },
  chev: { fontSize: 26, color: C.inkFaint, lineHeight: 28 },
  soft: { color: C.inkSoft, fontSize: 14 },
  label: { fontSize: 13, color: C.inkFaint, marginBottom: -6 },
  pending: { backgroundColor: C.ochreSoft, borderLeftWidth: 3, borderLeftColor: C.ochre, paddingVertical: 10, paddingHorizontal: 12 },
  pendingText: { color: C.ink, fontSize: 14 },
  langRow: { flexDirection: "row", gap: 0 },
  chip: { borderWidth: 1, borderColor: C.rule, marginRight: -1, paddingHorizontal: 16, paddingVertical: 9, backgroundColor: C.panel },
  chipOn: { backgroundColor: C.ink, borderColor: C.ink },
  chipText: { fontSize: 15, color: C.inkSoft },
  chipTextOn: { color: "#fff" },
  input: { backgroundColor: C.panel, borderWidth: 1, borderColor: C.rule, paddingHorizontal: 12, paddingVertical: 11, fontSize: 16, color: C.ink },
  btn: { backgroundColor: C.steel, paddingVertical: 14, alignItems: "center" },
  btnText: { color: "#fff", fontSize: 16, fontWeight: "500" },
  err: { color: C.alarm, backgroundColor: C.alarmSoft, borderLeftWidth: 3, borderLeftColor: C.alarm, padding: 10, fontSize: 14 },
  link: { color: C.steel, fontSize: 15, fontWeight: "500" },
  tableHead: { flexDirection: "row", justifyContent: "space-between", paddingBottom: 6, borderBottomWidth: 1, borderBottomColor: C.ink, marginTop: 4 },
  th: { fontSize: 13, color: C.inkFaint },
  line: { flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: C.ruleSoft },
  lineName: { fontSize: 16, color: C.ink },
  lineQty: { fontSize: 18, fontWeight: "600", color: C.ink, minWidth: 40, textAlign: "right" },
});
