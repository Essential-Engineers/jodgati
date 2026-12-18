// Settings, strings, API calls and the offline outbox (CA-6). No request or matching
// logic lives in the app (CA-10): it captures, uploads and shows what the server decided.
import AsyncStorage from "@react-native-async-storage/async-storage";
import { Directory, File, Paths } from "expo-file-system";
import { fetch } from "expo/fetch";

export type Lang = "en" | "hi" | "mr";
export type Mode = "measure" | "markings" | "register";
// token: session from signing in to the accounts app. No token means the local three-phone demo,
// which has no logins (./run-demo.sh) and picks a persona instead.
export type Settings = { server: string; userId: number; memberId: number; name: string; lang: Lang; token?: string };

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
  setup_title: { en: "Connect to Jodgati", hi: "जोड़गति से जोड़ें", mr: "जोडगतीशी जोडा" },
  server: { en: "Server address", hi: "सर्वर पता", mr: "सर्व्हर पत्ता" },
  load_users: { en: "Find users", hi: "यूज़र खोजें", mr: "युजर शोधा" },
  switch: { en: "Switch user", hi: "यूज़र बदलें", mr: "युजर बदला" },
  photos: { en: "Take a photo", hi: "फ़ोटो लें", mr: "फोटो घ्या" },
  stock: { en: "Stock", hi: "स्टॉक", mr: "स्टॉक" },
  stores_sub: { en: "Your private stock list", hi: "आपकी निजी स्टॉक सूची", mr: "तुमची खाजगी स्टॉक यादी" },
  setup_sub: { en: "Photos of parts and store registers, checked by the server.", hi: "पार्ट और स्टोर रजिस्टर की फ़ोटो, सर्वर से जांची हुई।", mr: "पार्ट आणि स्टोअर रजिस्टरचे फोटो, सर्व्हरकडून तपासलेले." },
  part: { en: "Part", hi: "पार्ट", mr: "पार्ट" },
  qty: { en: "Qty", hi: "मात्रा", mr: "संख्या" },
  no_stock: { en: "No stock lines yet. Photograph a register page or add lines on the website.", hi: "अभी कोई स्टॉक नहीं। रजिस्टर का पन्ना फ़ोटो करें या वेबसाइट पर लाइनें जोड़ें।", mr: "अजून स्टॉक नाही. रजिस्टरचे पान फोटो करा किंवा वेबसाइटवर ओळी जोडा." },
  connect: { en: "Connect", hi: "जोड़ें", mr: "जोडा" },
  email: { en: "Work email", hi: "काम का ईमेल", mr: "कामाचा ईमेल" },
  passphrase: { en: "Passphrase", hi: "पासफ़्रेज़", mr: "पासफ्रेज" },
  sign_in: { en: "Sign in", hi: "साइन इन करें", mr: "साइन इन करा" },
  held: { en: "Too many photos for now. This one is saved and will be sent in a few minutes.", hi: "अभी बहुत सारी फ़ोटो हो गईं। यह सेव है और कुछ मिनट में भेजी जाएगी।", mr: "सध्या खूप फोटो झाले. हा सेव्ह आहे आणि काही मिनिटांत पाठवला जाईल." },
  signed_out: { en: "Your session ended. Sign in again; queued photos are kept.", hi: "आपका सेशन खत्म हुआ। फिर साइन इन करें; बाकी फ़ोटो सुरक्षित हैं।", mr: "तुमचे सेशन संपले. पुन्हा साइन इन करा; बाकी फोटो सुरक्षित आहेत." },
  use_on_web: { en: "To ask nearby, enter this marking in Find a part on the Jodgati website.", hi: "पास में पूछने के लिए यह मार्किंग जोड़गति वेबसाइट पर Find a part में लिखें।", mr: "जवळ विचारण्यासाठी ही मार्किंग जोडगती वेबसाइटवर Find a part मध्ये लिहा." },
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
  ask_title: { en: "Ask nearby for this part", hi: "यह पार्ट पास में पूछें", mr: "हा पार्ट जवळ विचारा" },
  how_many: { en: "How many", hi: "कितने", mr: "किती" },
  line_stopped: { en: "Line stopped", hi: "लाइन बंद", mr: "लाइन बंद" },
  yes: { en: "Yes", hi: "हाँ", mr: "हो" },
  no: { en: "No", hi: "नहीं", mr: "नाही" },
  ask_send: { en: "Ask nearby", hi: "पास में पूछें", mr: "जवळ विचारा" },
  ask_sent: { en: "Request sent to nearby suppliers. Offers appear in Find a part on the Jodgati website.", hi: "पास के सप्लायरों को अनुरोध भेजा। ऑफ़र जोड़गति वेबसाइट पर Find a part में दिखेंगे।", mr: "जवळच्या सप्लायरना विनंती पाठवली. ऑफर जोडगती वेबसाइटवर Find a part मध्ये दिसतील." },
  not_requester: { en: "This account cannot ask for parts. Use a factory account.", hi: "यह खाता पार्ट नहीं मांग सकता। फ़ैक्टरी खाते का उपयोग करें।", mr: "हे खाते पार्ट मागू शकत नाही. फॅक्टरी खाते वापरा." },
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

type Conn = Pick<Settings, "server" | "token">;

// The accounts app keeps sessions in a browser cookie; the phone sends the same token as a header.
function auth(settings: Conn): Record<string, string> {
  return settings.token ? { Authorization: `Bearer ${settings.token}` } : {};
}

/** The session is missing or expired: sign in again. Never a reason to drop queued photos. */
export class AuthError extends Error {}

function check(r: Response) {
  if (r.status === 401) throw new AuthError("401");
  if (!r.ok) throw new Error(`${r.status}`);
}

export async function getJSON(settings: Conn, path: string) {
  const r = await fetch(`${settings.server}${path}`, { headers: auth(settings) });
  check(r);
  return r.json();
}

export async function postJSON(settings: Conn, path: string, body?: any) {
  const r = await fetch(`${settings.server}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...auth(settings) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  check(r);
  return r.json();
}

/** Ask nearby suppliers for the part a photo identified: create the request, then send it (same API as the website). */
export async function askNearby(settings: Settings, marking: string, qty: number, lineDown: boolean) {
  const post = async (path: string, body?: any) => {
    const r = await fetch(`${settings.server}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...auth(settings) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    if (r.status === 401) throw new AuthError("401");
    if (!r.ok) {
      const detail = await r.json().then((j: any) => j.detail, () => null);
      throw new Error(r.status === 403 ? "403" : typeof detail === "string" ? detail : `${r.status}`);
    }
    return r.json();
  };
  const req = await post("/api/requests", { user_id: settings.userId, marking, qty, urgency: lineDown ? "line_down" : "planned" });
  await post(`/api/requests/${req.id}/confirm`);
  return req.id as number;
}

/** Sign in to the accounts app. Returns the session token and who is signed in. */
export async function signIn(server: string, email: string, password: string) {
  const r = await fetch(`${server}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: email.trim(), password, app: true }),
  });
  if (!r.ok) {
    const detail = await r.json().then((j: any) => j.detail, () => null);
    throw new Error(typeof detail === "string" ? detail : `${r.status}`);
  }
  return r.json();
}

const ENDPOINT: Record<Mode, string> = {
  measure: "/api/identify/measure",
  markings: "/api/identify/markings",
  register: "/api/stock/register-photo",
};

export class OfflineError extends Error {}
/** The server's photo limit is reached for now. The photo stays queued. */
export class HeldError extends Error {
  constructor(public status: number) {
    super(`held ${status}`);
  }
}
export class ServerError extends Error {
  constructor(public status: number) {
    super(`server ${status}`);
  }
}

// Photos being sent right now. The shutter uploads at once and the retry loop runs every 10 s;
// without this both could send the same photo together, which doubles the vision cost.
const sending = new Set<string>();

export async function upload(settings: Settings, item: OutboxItem): Promise<any> {
  if (sending.has(item.id)) throw new OfflineError("already sending");
  sending.add(item.id);
  try {
    return await send(settings, item);
  } finally {
    sending.delete(item.id);
  }
}

async function send(settings: Settings, item: OutboxItem): Promise<any> {
  const fd = new FormData();
  // explicit filename: without one the server reads the part as text, not a file
  (fd as any).append("file", new File(item.uri), `${item.mode}-${item.id}.jpg`);
  fd.append("user_id", String(settings.userId));
  fd.append("member_id", String(settings.memberId));
  fd.append("lang", settings.lang);
  let r;
  try {
    r = await fetch(`${settings.server}${ENDPOINT[item.mode]}`, { method: "POST", body: fd, headers: auth(settings) });
  } catch {
    throw new OfflineError("offline");
  }
  if (r.status === 401) throw new AuthError("401");
  // too many photos for now: keep it and try again later. Any other refusal will not change on retry.
  if (r.status === 429) throw new HeldError(r.status);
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
    // the shutter sends a fresh photo itself; the loop only retries ones it could not send
    if (sending.has(item.id) || Date.now() - Date.parse(item.createdAt) < 30000) continue;
    try {
      const result = await upload(settings, item);
      await remove(item.id);
      done.push({ item, result });
    } catch (e) {
      if (e instanceof ServerError) {
        await remove(item.id); // the server rejected it; retrying will not help
        continue;
      }
      if (e instanceof AuthError) throw e; // keep everything; the app asks to sign in again
      break; // still offline; keep order
    }
  }
  return done;
}
