// Settings, strings, API calls and the offline outbox (CA-6). No request or matching
// logic lives in the app (CA-10): it captures, uploads and shows what the server decided.
import AsyncStorage from "@react-native-async-storage/async-storage";
import { Directory, File, Paths } from "expo-file-system";
import { fetch } from "expo/fetch";

export type Lang = "en" | "hi" | "mr";
export type Mode = "measure" | "markings" | "register";
export type Settings = { server: string; userId: number; memberId: number; name: string; lang: Lang };

const SETTINGS_KEY = "pn.settings";
const OUTBOX_KEY = "pn.outbox";

export async function loadSettings(): Promise<Settings | null> {
  const raw = await AsyncStorage.getItem(SETTINGS_KEY);
  return raw ? JSON.parse(raw) : null;
}

export async function saveSettings(s: Settings) {
  await AsyncStorage.setItem(SETTINGS_KEY, JSON.stringify(s));
}

// ---------------------------------------------------------------- strings (LO-1)

const S: Record<string, Record<Lang, string>> = {
  setup_title: { en: "Connect to Yantrasetu", hi: "यंत्रसेतु से जोड़ें", mr: "यंत्रसेतुशी जोडा" },
  server: { en: "Server address", hi: "सर्वर पता", mr: "सर्व्हर पत्ता" },
  load_users: { en: "Find users", hi: "यूज़र खोजें", mr: "युजर शोधा" },
  who: { en: "Who is using this phone?", hi: "यह फ़ोन कौन चला रहा है?", mr: "हा फोन कोण वापरत आहे?" },
  measure: { en: "Measure part", hi: "पार्ट नापें", mr: "पार्ट मोजा" },
  measure_sub: { en: "Bearing on the measuring card", hi: "बेयरिंग को मापने वाले कार्ड पर रखें", mr: "बेअरिंग मोजण्याच्या कार्डवर ठेवा" },
  markings: { en: "Read markings", hi: "मार्किंग पढ़ें", mr: "मार्किंग वाचा" },
  markings_sub: { en: "Number printed on the part or box", hi: "पार्ट या डिब्बे पर छपा नंबर", mr: "पार्ट किंवा खोक्यावरील नंबर" },
  register: { en: "Register pages", hi: "रजिस्टर के पन्ने", mr: "रजिस्टरची पाने" },
  register_sub: { en: "Add stock from a store register", hi: "स्टोर रजिस्टर से स्टॉक जोड़ें", mr: "स्टोअर रजिस्टरमधून स्टॉक जोडा" },
  stores: { en: "My stores", hi: "मेरा स्टॉक", mr: "माझा स्टॉक" },
  waiting: { en: "waiting to upload", hi: "अपलोड बाकी", mr: "अपलोड बाकी" },
  hint_measure: { en: "Card flat, all 4 corner squares in view, phone level about 30 cm above", hi: "कार्ड सपाट, चारों कोने के चौकोर दिखें, फ़ोन सीधा, लगभग 30 cm ऊपर", mr: "कार्ड सपाट, चारही कोपऱ्यातील चौकोन दिसावे, फोन सरळ, सुमारे 30 cm वर" },
  hint_markings: { en: "Fill the circle with the printed number. Hold steady", hi: "छपे नंबर से गोला भरें। फ़ोन स्थिर रखें", mr: "छापलेल्या नंबरने वर्तुळ भरा. फोन स्थिर ठेवा" },
  hint_register: { en: "Whole page inside the frame, flat, good light", hi: "पूरा पन्ना फ्रेम में, सपाट, अच्छी रोशनी", mr: "संपूर्ण पान फ्रेममध्ये, सपाट, चांगला उजेड" },
  level: { en: "Hold the phone level", hi: "फ़ोन सीधा रखें", mr: "फोन सरळ धरा" },
  level_ok: { en: "Level. Hold still", hi: "सीधा है। स्थिर रखें", mr: "सरळ आहे. स्थिर ठेवा" },
  shoot: { en: "Take photo", hi: "फ़ोटो लें", mr: "फोटो घ्या" },
  back: { en: "Back", hi: "वापस", mr: "मागे" },
  uploading: { en: "Checking the photo", hi: "फ़ोटो जांच रहे हैं", mr: "फोटो तपासत आहोत" },
  server_error: { en: "The server could not use this photo. Retake it.", hi: "सर्वर यह फ़ोटो इस्तेमाल नहीं कर पाया। फिर से लें।", mr: "सर्व्हरला हा फोटो वापरता आला नाही. पुन्हा घ्या." },
  saved_offline: { en: "No network. Saved, will upload when online.", hi: "नेटवर्क नहीं। सेव है, ऑनलाइन होते ही अपलोड होगा।", mr: "नेटवर्क नाही. सेव्ह केले, ऑनलाइन झाल्यावर अपलोड होईल." },
  retake: { en: "Retake", hi: "फिर से लें", mr: "पुन्हा घ्या" },
  read_as: { en: "Read as", hi: "पढ़ा गया", mr: "वाचले" },
  ask_nearby: { en: "Ask nearby (continue in chat)", hi: "पास में पूछें (चैट में आगे)", mr: "जवळ विचारा (चॅटमध्ये पुढे)" },
  sent_to_chat: { en: "Sent to your chat. Confirm the part there.", hi: "आपकी चैट में भेजा। वहीं पार्ट की पुष्टि करें।", mr: "तुमच्या चॅटमध्ये पाठवले. तिथे पार्टची खात्री करा." },
  save_lines: { en: "Save lines", hi: "लाइनें सेव करें", mr: "ओळी सेव्ह करा" },
  needs_review: { en: "needs review", hi: "जांच ज़रूरी", mr: "तपासणी आवश्यक" },
  measured: { en: "Measured", hi: "नापा", mr: "मोजले" },
  nearest: { en: "Nearest standard sizes", hi: "सबसे नज़दीकी स्टैंडर्ड साइज़", mr: "जवळचे स्टँडर्ड साइज" },
  width_note: { en: "Width and seal type: confirm in chat or with a vernier.", hi: "चौड़ाई और सील प्रकार: चैट में या वर्नियर से पुष्टि करें।", mr: "रुंदी आणि सील प्रकार: चॅटमध्ये किंवा व्हर्नियरने खात्री करा." },
  unreadable: { en: "Could not read a valid part number. Retake closer, or type it in chat.", hi: "सही पार्ट नंबर नहीं पढ़ पाए। पास से फिर लें, या चैट में लिखें।", mr: "योग्य पार्ट नंबर वाचता आला नाही. जवळून पुन्हा घ्या, किंवा चॅटमध्ये लिहा." },
  search: { en: "Search", hi: "खोजें", mr: "शोधा" },
  may_have: { en: "old record", hi: "पुराना रिकॉर्ड", mr: "जुनी नोंद" },
  days: { en: "days", hi: "दिन", mr: "दिवस" },
  r_marker_hidden: { en: "Retake: a corner square is hidden", hi: "फिर से लें: एक कोने का चौकोर छिपा है", mr: "पुन्हा घ्या: एक कोपऱ्याचा चौकोन लपला आहे" },
  r_tilt: { en: "Retake from directly above", hi: "ठीक ऊपर से फिर लें", mr: "थेट वरून पुन्हा घ्या" },
  r_blur: { en: "Retake: photo is blurred, hold still", hi: "फिर से लें: फ़ोटो धुंधली है, स्थिर रखें", mr: "पुन्हा घ्या: फोटो अस्पष्ट आहे, स्थिर ठेवा" },
  r_no_part: { en: "Retake: place the part in the middle of the card", hi: "फिर से लें: पार्ट कार्ड के बीच में रखें", mr: "पुन्हा घ्या: पार्ट कार्डच्या मध्यभागी ठेवा" },
  r_part_off_centre: { en: "Retake: the part touches the edge, move it to the middle", hi: "फिर से लें: पार्ट किनारे पर है, बीच में रखें", mr: "पुन्हा घ्या: पार्ट कडेला आहे, मध्यभागी ठेवा" },
  r_no_bore: { en: "Retake: lay the part flat so the hole shows", hi: "फिर से लें: पार्ट सपाट रखें ताकि छेद दिखे", mr: "पुन्हा घ्या: पार्ट सपाट ठेवा म्हणजे छिद्र दिसेल" },
  r_not_round: { en: "Retake: the part looks tilted or covered", hi: "फिर से लें: पार्ट तिरछा या ढका दिखता है", mr: "पुन्हा घ्या: पार्ट तिरका किंवा झाकलेला दिसतो" },
  r_unreadable: { en: "Retake: could not open the photo", hi: "फिर से लें: फ़ोटो नहीं खुली", mr: "पुन्हा घ्या: फोटो उघडला नाही" },
  r_not_available: { en: "Measurement is not available on this server", hi: "इस सर्वर पर नापना उपलब्ध नहीं", mr: "या सर्व्हरवर मोजणे उपलब्ध नाही" },
};

export function t(lang: Lang, key: string): string {
  return S[key]?.[lang] ?? S[key]?.en ?? key;
}

// ---------------------------------------------------------------- API

export async function getJSON(settings: Pick<Settings, "server">, path: string) {
  const r = await fetch(`${settings.server}${path}`);
  if (!r.ok) throw new Error(`${r.status}`);
  return r.json();
}

export async function postJSON(settings: Settings, path: string, body?: any) {
  const r = await fetch(`${settings.server}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!r.ok) throw new Error(`${r.status}`);
  return r.json();
}

const ENDPOINT: Record<Mode, string> = {
  measure: "/api/identify/measure",
  markings: "/api/identify/markings",
  register: "/api/stock/register-photo",
};

export class OfflineError extends Error {}
export class ServerError extends Error {
  constructor(public status: number) {
    super(`server ${status}`);
  }
}

export async function upload(settings: Settings, item: OutboxItem): Promise<any> {
  const fd = new FormData();
  // explicit filename: without one the server reads the part as text, not a file
  (fd as any).append("file", new File(item.uri), `${item.mode}-${item.id}.jpg`);
  fd.append("user_id", String(settings.userId));
  fd.append("member_id", String(settings.memberId));
  fd.append("lang", settings.lang);
  let r;
  try {
    r = await fetch(`${settings.server}${ENDPOINT[item.mode]}`, { method: "POST", body: fd });
  } catch {
    throw new OfflineError("offline");
  }
  if (!r.ok) throw new ServerError(r.status);
  return r.json();
}

// ---------------------------------------------------------------- outbox (CA-6)

export type OutboxItem = { id: string; mode: Mode; uri: string; createdAt: string; meta: any };

function outboxDir(): Directory {
  const d = new Directory(Paths.document, "outbox");
  if (!d.exists) d.create();
  return d;
}

export async function readOutbox(): Promise<OutboxItem[]> {
  const raw = await AsyncStorage.getItem(OUTBOX_KEY);
  return raw ? JSON.parse(raw) : [];
}

async function writeOutbox(items: OutboxItem[]) {
  await AsyncStorage.setItem(OUTBOX_KEY, JSON.stringify(items));
}

/** Copy the temporary camera file somewhere permanent and queue it. */
export async function enqueue(mode: Mode, tmpUri: string, meta: any): Promise<OutboxItem> {
  const id = `${Date.now()}-${Math.round(Math.random() * 1e6)}`;
  const dest = new File(outboxDir(), `${mode}-${id}.jpg`);
  await new File(tmpUri).copy(dest);
  const item = { id, mode, uri: dest.uri, createdAt: new Date().toISOString(), meta };
  await writeOutbox([...(await readOutbox()), item]);
  return item;
}

export async function remove(id: string) {
  const items = await readOutbox();
  const it = items.find((i) => i.id === id);
  if (it) {
    try {
      const f = new File(it.uri);
      if (f.exists) f.delete();
    } catch {
      /* already gone */
    }
  }
  await writeOutbox(items.filter((i) => i.id !== id));
}

/** Try to upload everything queued. Returns results for the items that went through. */
export async function flush(settings: Settings): Promise<{ item: OutboxItem; result: any }[]> {
  const done: { item: OutboxItem; result: any }[] = [];
  for (const item of await readOutbox()) {
    try {
      const result = await upload(settings, item);
      await remove(item.id);
      done.push({ item, result });
    } catch (e) {
      if (e instanceof ServerError) {
        await remove(item.id); // the server rejected it; retrying will not help
        continue;
      }
      break; // still offline; keep order
    }
  }
  return done;
}
