// Guided capture (CA-1 to CA-4). The rules are enforced here, before the photo exists:
// measure and register need the phone level; measure auto-captures after 1 s level and still.
import { CameraView, useCameraPermissions } from "expo-camera";
import { Accelerometer } from "expo-sensors";
import { useEffect, useRef, useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";
import { C } from "./theme";
import { AuthError, enqueue, HeldError, Mode, OfflineError, remove, Settings, t, upload } from "./lib";

const LEVEL_DEG = 6; // shutter allowed below this tilt
const AUTO_DEG = 4; // auto-capture below this tilt, held for AUTO_MS
const AUTO_MS = 1000;

export default function CaptureScreen({
  mode,
  settings,
  onDone,
  onBack,
  onSignedOut,
}: {
  mode: Mode;
  settings: Settings;
  onDone: (result: any, mode: Mode) => void;
  onBack: () => void;
  onSignedOut: () => void;
}) {
  const L = settings.lang;
  const [perm, requestPerm] = useCameraPermissions();
  const cam = useRef<CameraView>(null);
  const [ready, setReady] = useState(false);
  const [tilt, setTilt] = useState(90);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const levelSince = useRef<number | null>(null);
  const armed = useRef(true); // auto-capture fires once per "bring the phone level" gesture
  const needsLevel = mode !== "markings";

  useEffect(() => {
    if (!perm) requestPerm();
  }, [perm]);

  useEffect(() => {
    Accelerometer.setUpdateInterval(100);
    const sub = Accelerometer.addListener(({ x, y, z }) => {
      const deg = (Math.atan2(Math.sqrt(x * x + y * y), Math.abs(z)) * 180) / Math.PI;
      setTilt(deg);
    });
    return () => sub.remove();
  }, []);

  // auto-capture in Measure mode (CA-3)
  useEffect(() => {
    if (mode !== "measure" || busy || !ready) return;
    if (tilt > AUTO_DEG + 4) armed.current = true; // phone moved: allow the next auto shot
    if (tilt < AUTO_DEG && armed.current) {
      if (levelSince.current === null) levelSince.current = Date.now();
      else if (Date.now() - levelSince.current > AUTO_MS) {
        levelSince.current = null;
        armed.current = false;
        shoot();
      }
    } else levelSince.current = null;
  }, [tilt, busy, ready]);

  async function shoot() {
    if (!cam.current || busy) return;
    setBusy(true);
    setMsg(null);
    try {
      // full-resolution still, never a preview frame (CA-4)
      const pic = await cam.current.takePictureAsync({ quality: 0.92, exif: false });
      const item = await enqueue(mode, pic.uri, { tilt: Math.round(tilt), width: pic.width, height: pic.height });
      try {
        const result = await upload(settings, item);
        await remove(item.id);
        onDone(result, mode);
      } catch (e) {
        if (e instanceof OfflineError) setMsg(t(L, "saved_offline"));
        else if (e instanceof HeldError) setMsg(t(L, "held"));
        else if (e instanceof AuthError) onSignedOut();
        else {
          await remove(item.id);
          setMsg(t(L, "server_error"));
        }
      }
    } finally {
      setBusy(false);
    }
  }

  if (!perm?.granted) {
    return (
      <View style={styles.center}>
        <Pressable style={styles.btn} onPress={requestPerm}>
          <Text style={styles.btnText}>Allow camera</Text>
        </Pressable>
      </View>
    );
  }

  const level = tilt < LEVEL_DEG;
  const canShoot = ready && !busy && (!needsLevel || level);
  const hint = t(L, `hint_${mode}`);

  return (
    <View style={styles.full}>
      <CameraView ref={cam} style={styles.full} facing="back" onCameraReady={() => setReady(true)} animateShutter />
      <View style={StyleSheet.absoluteFill} pointerEvents="none">
        {mode === "measure" && <View style={styles.cardGuide}>{CORNERS.map((c) => <View key={c} style={[styles.corner, cornerPos[c]]} />)}</View>}
        {mode === "markings" && <View style={styles.circleGuide} />}
        {mode === "register" && <View style={styles.pageGuide} />}
      </View>
      <View style={styles.top}>
        <Pressable onPress={onBack} style={styles.back}>
          <Text style={styles.backText}>{t(L, "back")}</Text>
        </Pressable>
        <Text style={styles.hint}>{hint}</Text>
      </View>
      {needsLevel && (
        <View style={styles.levelWrap} pointerEvents="none">
          <View style={[styles.levelRing, level && styles.levelRingOk]}>
            <View
              style={[
                styles.bubble,
                level && styles.bubbleOk,
                { transform: [{ translateX: Math.max(-28, Math.min(28, tilt * 2)) }] },
              ]}
            />
          </View>
          <Text style={[styles.levelText, level && { color: "#9cc3e4" }]}>
            {level ? t(L, "level_ok") : t(L, "level")} ({Math.round(tilt)}°)
          </Text>
        </View>
      )}
      <View style={styles.bottom}>
        {msg && <Text style={styles.msg}>{msg}</Text>}
        {busy ? (
          <View style={styles.row}>
            <ActivityIndicator color="#fff" />
            <Text style={styles.busy}>{t(L, "uploading")}</Text>
          </View>
        ) : (
          <Pressable
            style={[styles.shutter, !canShoot && styles.shutterOff]}
            disabled={!canShoot}
            onPress={shoot}
            accessibilityLabel={t(L, "shoot")}
          >
            <View style={styles.shutterInner} />
          </Pressable>
        )}
      </View>
    </View>
  );
}

const CORNERS = ["tl", "tr", "br", "bl"] as const;
const cornerPos: Record<string, any> = {
  tl: { top: -2, left: -2 },
  tr: { top: -2, right: -2 },
  br: { bottom: -2, right: -2 },
  bl: { bottom: -2, left: -2 },
};

const styles = StyleSheet.create({
  full: { flex: 1, backgroundColor: "#000" },
  center: { flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: C.sheet },
  cardGuide: { position: "absolute", left: "8%", right: "8%", top: "22%", aspectRatio: 1, borderWidth: 1, borderColor: "#ffffff88" },
  corner: { position: "absolute", width: 30, height: 30, borderWidth: 3, borderColor: "#fff" },
  circleGuide: { position: "absolute", alignSelf: "center", top: "28%", width: "70%", aspectRatio: 1, borderRadius: 999, borderWidth: 2, borderColor: "#fff" },
  pageGuide: { position: "absolute", left: "7%", right: "7%", top: "15%", bottom: "21%", borderWidth: 2, borderColor: "#fff" },
  top: { position: "absolute", top: 44, left: 16, right: 16, gap: 10 },
  back: { alignSelf: "flex-start", backgroundColor: "#1c2226cc", paddingHorizontal: 14, paddingVertical: 8 },
  backText: { color: "#fff", fontSize: 15, fontWeight: "500" },
  hint: { color: "#fff", fontSize: 16, lineHeight: 22, backgroundColor: "#1c2226cc", paddingVertical: 10, paddingHorizontal: 12 },
  levelWrap: { position: "absolute", bottom: 150, alignSelf: "center", alignItems: "center" },
  levelRing: { width: 96, height: 24, borderWidth: 2, borderColor: "#fff", justifyContent: "center", alignItems: "center", backgroundColor: "#1c222699" },
  levelRingOk: { borderColor: "#9cc3e4" },
  bubble: { width: 16, height: 16, borderRadius: 8, backgroundColor: C.ochre },
  bubbleOk: { backgroundColor: "#9cc3e4" },
  levelText: { color: "#fff", marginTop: 8, fontSize: 14, backgroundColor: "#1c2226cc", paddingHorizontal: 10, paddingVertical: 3 },
  bottom: { position: "absolute", bottom: 40, left: 0, right: 0, alignItems: "center" },
  msg: { color: "#fff", backgroundColor: "#1c2226e6", borderLeftWidth: 3, borderLeftColor: C.ochre, padding: 10, marginBottom: 14, marginHorizontal: 16, fontSize: 15 },
  row: { flexDirection: "row", alignItems: "center", gap: 10 },
  busy: { color: "#fff", fontSize: 16 },
  shutter: { width: 76, height: 76, borderRadius: 38, borderWidth: 4, borderColor: "#fff", alignItems: "center", justifyContent: "center" },
  shutterOff: { opacity: 0.35 },
  shutterInner: { width: 58, height: 58, borderRadius: 29, backgroundColor: "#fff" },
  btn: { backgroundColor: C.steel, paddingHorizontal: 20, paddingVertical: 13 },
  btnText: { color: "#fff", fontSize: 16 },
});
