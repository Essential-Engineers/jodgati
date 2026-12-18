// Server results for confirm or retake (CA-5, CA-7). A signed-in factory asks nearby from a markings read;
// the demo hands off to chat (CA-10). Register rows are saved here after review.
import { useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { C } from "./theme";
import { askNearby, AuthError, Mode, postJSON, Settings, t } from "./lib";

export default function Review({
  mode,
  result,
  settings,
  onRetake,
  onHome,
  onSignedOut,
}: {
  mode: Mode;
  result: any;
  settings: Settings;
  onRetake: () => void;
  onHome: () => void;
  onSignedOut: () => void;
}) {
  const L = settings.lang;
  const [note, setNote] = useState<string | null>(null);
  // The chat hand-off exists only in the local demo; the accounts app takes requests on its website.
  const demo = !settings.token;

  async function call(path: string, body?: any) {
    try {
      return await postJSON(settings, path, body);
    } catch (e) {
      if (e instanceof AuthError) onSignedOut();
      else setNote(t(L, "server_error"));
      return null;
    }
  }

  async function toChat(text: string) {
    if (await call(`/api/sim/${settings.userId}/send`, { text })) setNote(t(L, "sent_to_chat"));
  }

  async function saveRows() {
    const r = await call(`/api/stock/import/${result.id}/commit`);
    if (r) setNote(`${r.saved} OK, ${r.review} ${t(L, "needs_review")}`);
  }

  // Signed-in factories send the request from here; the website then shows the offers.
  const [qty, setQty] = useState("1");
  const [lineDown, setLineDown] = useState(true);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  async function send(marking: string) {
    setBusy(true);
    try {
      await askNearby(settings, marking, Math.max(1, parseInt(qty, 10) || 1), lineDown);
      setSent(true);
      setNote(t(L, "ask_sent"));
    } catch (e: any) {
      if (e instanceof AuthError) onSignedOut();
      else setNote(e.message === "403" ? t(L, "not_requester") : e.message || t(L, "server_error"));
    } finally {
      setBusy(false);
    }
  }
  const askForm = (marking: string) => (
    <View style={styles.form}>
      <Text style={styles.formTitle}>{t(L, "ask_title")}</Text>
      <View style={styles.formRow}>
        <Text style={styles.formLabel}>{t(L, "how_many")}</Text>
        <TextInput style={styles.qty} keyboardType="number-pad" maxLength={4} value={qty} onChangeText={setQty} editable={!sent} />
      </View>
      <View style={styles.formRow}>
        <Text style={styles.formLabel}>{t(L, "line_stopped")}</Text>
        <View style={{ flexDirection: "row" }}>
          {[true, false].map((v) => (
            <Pressable key={String(v)} disabled={sent} style={[styles.seg, lineDown === v && styles.segOn]} onPress={() => setLineDown(v)}>
              <Text style={[styles.segText, lineDown === v && { color: "#fff" }]}>{t(L, v ? "yes" : "no")}</Text>
            </Pressable>
          ))}
        </View>
      </View>
      {!sent && (
        <Pressable style={[styles.btn, busy && { opacity: 0.5 }]} disabled={busy} onPress={() => send(marking)}>
          <Text style={styles.btnText}>{t(L, "ask_send")}</Text>
        </Pressable>
      )}
    </View>
  );

  const ask = (text: string) =>
    demo ? (
      <Pressable style={styles.btn} onPress={() => toChat(text)}>
        <Text style={styles.btnText}>{t(L, "ask_nearby")}</Text>
      </Pressable>
    ) : (
      <Text style={styles.soft}>{t(L, "use_on_web")}</Text>
    );

  let body: any = null;
  if (mode === "measure") {
    if (!result.ok) {
      body = <Text style={styles.alarm}>{t(L, `r_${result.retake}`)}{result.missing ? `: ${result.missing.join(", ")}` : ""}</Text>;
    } else {
      body = (
        <>
          <Text style={styles.big}>
            {t(L, "measured")}: {result.id_mm} x {result.od_mm} mm
          </Text>
          <Text style={styles.label}>{t(L, "nearest")}</Text>
          {(result.candidates ?? []).map((c: any) => (
            <View key={c.spec_id} style={styles.card}>
              <Text style={styles.part}>{c.label}</Text>
              <Text style={styles.soft}>± {c.error_mm} mm</Text>
            </View>
          ))}
          <Text style={styles.soft}>{t(L, "width_note")}</Text>
          {result.candidates?.length > 0 && ask(`bearing id ${result.id_mm} od ${result.od_mm}`)}
        </>
      );
    }
  } else if (mode === "markings") {
    const c = result.result?.candidates?.[0];
    body = !c ? (
      <Text style={styles.alarm}>{t(L, "unreadable")}</Text>
    ) : (
      <>
        <Text style={styles.label}>{t(L, "read_as")}: {`"${result.text}"`}</Text>
        <View style={styles.card}>
          <Text style={styles.part}>{c.label}</Text>
          {c.notes_text.map((n: string) => (
            <Text key={n} style={styles.soft}>
              {n}
            </Text>
          ))}
        </View>
        {demo ? ask(result.text) : askForm(result.text)}
      </>
    );
  } else {
    body = !result.rows ? (
      <Text style={styles.alarm}>{t(L, "unreadable")}</Text>
    ) : (
      <>
        {result.rows.map((r: any, i: number) => (
          <View key={i} style={[styles.card, r.status !== "ok" && styles.cardReview]}>
            <Text style={styles.part}>{r.status === "ok" ? `${r.display}  x${r.qty}` : r.raw}</Text>
            <Text style={styles.soft}>{r.status === "ok" ? (r.raws ?? [r.raw]).join(" / ") : t(L, "needs_review")}</Text>
          </View>
        ))}
        <Pressable style={styles.btn} onPress={saveRows}>
          <Text style={styles.btnText}>
            {t(L, "save_lines")} ({result.n_ok})
          </Text>
        </Pressable>
      </>
    );
  }

  return (
    <ScrollView style={styles.wrap} contentContainerStyle={{ paddingHorizontal: 20, paddingTop: 56, paddingBottom: 40, gap: 10 }}>
      {body}
      {note && <Text style={styles.note}>{note}</Text>}
      <View style={styles.row}>
        <Pressable style={styles.quiet} onPress={onRetake}>
          <Text style={styles.quietText}>{t(L, "retake")}</Text>
        </Pressable>
        <Pressable style={styles.quiet} onPress={onHome}>
          <Text style={styles.quietText}>{t(L, "back")}</Text>
        </Pressable>
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  wrap: { flex: 1, backgroundColor: C.sheet },
  big: { fontSize: 24, fontWeight: "600", color: C.ink, paddingBottom: 12, borderBottomWidth: 1, borderBottomColor: C.ink },
  label: { color: C.inkFaint, fontSize: 14, paddingBottom: 10, borderBottomWidth: 1, borderBottomColor: C.ink },
  card: { backgroundColor: C.panel, paddingVertical: 12, paddingHorizontal: 14, borderLeftWidth: 3, borderLeftColor: C.steel, borderBottomWidth: 1, borderBottomColor: C.ruleSoft },
  cardReview: { borderLeftColor: C.ochre, backgroundColor: C.ochreSoft },
  part: { fontSize: 18, color: C.ink, fontWeight: "500" },
  soft: { color: C.inkFaint, fontSize: 14, marginTop: 3 },
  alarm: { color: C.alarm, backgroundColor: C.alarmSoft, borderLeftWidth: 3, borderLeftColor: C.alarm, padding: 12, fontSize: 16 },
  note: { backgroundColor: C.steelSoft, borderLeftWidth: 3, borderLeftColor: C.steel, padding: 12, color: C.ink, fontSize: 15 },
  btn: { backgroundColor: C.steel, paddingVertical: 15, alignItems: "center", marginTop: 6 },
  btnText: { color: "#fff", fontSize: 16, fontWeight: "500" },
  row: { flexDirection: "row", gap: 10, marginTop: 8 },
  quiet: { flex: 1, borderWidth: 1, borderColor: C.rule, backgroundColor: C.panel, paddingVertical: 13, alignItems: "center" },
  form: { marginTop: 8, borderTopWidth: 1, borderTopColor: C.ink, paddingTop: 12, gap: 10 },
  formTitle: { fontSize: 17, fontWeight: "600", color: C.ink },
  formRow: { flexDirection: "row", alignItems: "center", justifyContent: "space-between" },
  formLabel: { fontSize: 16, color: C.inkSoft },
  qty: { width: 72, borderWidth: 1, borderColor: C.rule, backgroundColor: C.panel, paddingVertical: 8, textAlign: "center", fontSize: 18, color: C.ink },
  seg: { borderWidth: 1, borderColor: C.rule, marginLeft: -1, paddingHorizontal: 18, paddingVertical: 8, backgroundColor: C.panel },
  segOn: { backgroundColor: C.ink, borderColor: C.ink },
  segText: { fontSize: 15, color: C.inkSoft },
  quietText: { color: C.inkSoft, fontSize: 15, fontWeight: "500" },
});
