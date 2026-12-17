"""Source of truth for UI strings. Run to regenerate yantrasetu/convo/i18n/*.json.
Hindi and Marathi need native-speaker review (LO-4)."""
import json
from pathlib import Path

S = {}
def k(key, en, hi, mr):
    S[key] = (en, hi, mr)

# families, values, tiers, urgency
k("fam.BRG-DGBB", "Bearing", "बेयरिंग", "बेअरिंग")
k("fam.SEAL-RSS", "Oil seal", "ऑइल सील", "ऑइल सील")
k("fam.VBELT", "V-belt", "वी-बेल्ट", "व्ही-बेल्ट")
k("fam.CHAIN", "Chain", "चेन", "चेन")
k("val.open", "open", "खुला", "उघडा")
k("val.shield1", "1 metal shield", "1 मेटल शील्ड", "1 मेटल शील्ड")
k("val.shield2", "2 metal shields", "2 मेटल शील्ड", "2 मेटल शील्ड")
k("val.contact1", "1 rubber seal", "1 रबर सील", "1 रबर सील")
k("val.contact2", "2 rubber seals", "2 रबर सील", "2 रबर सील")
k("val.noncontact2", "2 non-contact seals", "2 नॉन-कॉन्टैक्ट सील", "2 नॉन-कॉन्टॅक्ट सील")
k("val.?", "not known", "पता नहीं", "माहीत नाही")
k("tier.EXACT", "Exact", "बिल्कुल वही", "अगदी तोच")
k("tier.EQUIVALENT", "Equivalent", "समकक्ष", "समतुल्य")
k("tier.CLOSE", "Close substitute, engineer must verify", "मिलता-जुलता, इंजीनियर जांचें", "जवळचा पर्याय, इंजिनिअरने तपासावा")
k("tier.MAYBE", "May stock", "शायद हो", "कदाचित असेल")
k("tier.MAYBE_REPAIR", "Repair / make", "रिपेयर / बनाना", "दुरुस्ती / बनवणे")
k("urg.line_down", "Line down", "लाइन बंद", "लाइन बंद")
k("urg.24h", "Within 24 h", "24 घंटे में", "24 तासांत")
k("urg.planned", "Planned", "प्लान्ड", "नियोजित")
k("ago.unknown", "not confirmed", "पुष्टि नहीं", "खात्री नाही")
k("ago.today", "confirmed today", "आज पुष्टि", "आज खात्री")
k("ago.days", "last confirmed {n} days ago", "{n} दिन पहले पुष्टि", "{n} दिवसांपूर्वी खात्री")
for st, en, hi, mr in [
    ("DRAFT", "draft", "ड्राफ्ट", "मसुदा"), ("IDENTIFIED", "identified", "पहचाना", "ओळखले"),
    ("BROADCASTING", "asking holders", "पूछ रहे हैं", "विचारत आहोत"), ("OFFERED", "offer received", "ऑफर मिली", "ऑफर आली"),
    ("ACCEPTED", "accepted", "स्वीकार", "स्वीकारले"), ("IN_TRANSIT", "on the way", "रास्ते में", "रस्त्यात"),
    ("DELIVERED", "delivered", "पहुंच गया", "पोहोचले"), ("CLOSED", "closed", "बंद", "बंद"),
    ("UNFILLED", "not found nearby", "पास में नहीं मिला", "जवळ मिळाले नाही"), ("CANCELLED", "cancelled", "रद्द", "रद्द")]:
    k(f"st.{st}", en, hi, mr)

# reasons
k("reason.seal_unknown", "seal type not known (want {want}, have {have})", "सील का प्रकार पता नहीं (चाहिए {want}, है {have})", "सील प्रकार माहीत नाही (हवे {want}, आहे {have})")
k("reason.seal_differs", "seal differs: want {want}, have {have}", "सील अलग: चाहिए {want}, है {have}", "सील वेगळे: हवे {want}, आहे {have}")
k("reason.seal_contact_vs_noncontact", "contact vs non-contact seal: want {want}, have {have}", "कॉन्टैक्ट बनाम नॉन-कॉन्टैक्ट सील: चाहिए {want}, है {have}", "कॉन्टॅक्ट विरुद्ध नॉन-कॉन्टॅक्ट सील: हवे {want}, आहे {have}")
k("reason.clearance_unknown", "clearance not known, check C3/CN", "क्लीयरेंस पता नहीं, C3/CN जांचें", "क्लिअरन्स माहीत नाही, C3/CN तपासा")
k("reason.clearance_cm_c3", "NSK CM treated as C3, verify", "NSK CM को C3 माना, जांचें", "NSK CM ला C3 मानले, तपासा")
k("reason.clearance_differs", "clearance differs: want {want}, have {have}", "क्लीयरेंस अलग: चाहिए {want}, है {have}", "क्लिअरन्स वेगळा: हवे {want}, आहे {have}")
k("reason.extra_suffix", "other suffix differs: {want} vs {have}", "दूसरा सफ़िक्स अलग: {want} बनाम {have}", "इतर सफिक्स वेगळा: {want} विरुद्ध {have}")
k("reason.llb_conflict", "NTN LLB: sources disagree on seal type, verify", "NTN LLB: सील प्रकार पर स्रोत अलग, जांचें", "NTN LLB: सील प्रकारावर स्रोत वेगळे, तपासा")
k("reason.profile_unknown", "seal profile not known (TC/SC)", "सील प्रोफ़ाइल पता नहीं (TC/SC)", "सील प्रोफाइल माहीत नाही (TC/SC)")
k("reason.profile_differs", "profile differs: want {want}, have {have}", "प्रोफ़ाइल अलग: चाहिए {want}, है {have}", "प्रोफाइल वेगळे: हवे {want}, आहे {have}")
k("reason.mat_unknown", "material not known", "मटेरियल पता नहीं", "मटेरियल माहीत नाही")
k("reason.mat_differs", "material differs: want {want}, have {have}", "मटेरियल अलग: चाहिए {want}, है {have}", "मटेरियल वेगळे: हवे {want}, आहे {have}")
k("reason.chain_iso_ansi", "ISO {want} vs {have}: same pitch, check roller size", "ISO {want} बनाम {have}: पिच समान, रोलर साइज़ जांचें", "ISO {want} विरुद्ध {have}: पिच सारखा, रोलर साइज तपासा")
k("reason.strands_unknown", "number of strands not known", "स्ट्रैंड संख्या पता नहीं", "स्ट्रँड संख्या माहीत नाही")
k("reason.strands_differs", "strands differ", "स्ट्रैंड अलग", "स्ट्रँड वेगळे")
k("reason.belt_matched_set", "multi-belt drive: replace as a matched set", "कई बेल्ट वाली ड्राइव: पूरा सेट बदलें", "अनेक बेल्ट ड्राइव: पूर्ण सेट बदला")

# buttons
for key, en, hi, mr in [
    ("b.have", "Have it", "है", "आहे"), ("b.no", "Don't have", "नहीं है", "नाही"),
    ("b.equiv", "Have equivalent", "समकक्ष है", "समतुल्य आहे"), ("b.can_repair", "Can repair / make", "रिपेयर / बना सकते हैं", "दुरुस्ती / बनवू शकतो"),
    ("b.sell", "Sell", "बेचें", "विका"), ("b.borrow", "Borrow and replace", "उधार, बाद में नया लौटाएं", "उधार, नंतर नवीन परत"),
    ("b.skip_price", "Skip price", "कीमत छोड़ें", "किंमत वगळा"), ("b.accept", "Accept", "स्वीकार करें", "स्वीकारा"),
    ("b.decline", "Decline", "मना करें", "नाकारा"), ("b.approve", "Approve release", "रिलीज़ मंज़ूर", "रिलीज मंजूर"),
    ("b.handed", "Handed over", "सौंप दिया", "सुपूर्द केले"), ("b.picked", "Picked up", "उठा लिया", "उचलले"),
    ("b.received", "Part received", "पार्ट मिल गया", "पार्ट मिळाला"), ("b.restarted", "Line restarted", "लाइन चालू", "लाइन सुरू"),
    ("b.yes", "Yes", "हाँ", "होय"), ("b.edit", "Edit", "बदलें", "बदला"), ("b.vernier", "Measure with vernier", "वर्नियर से नापें", "व्हर्नियरने मोजा"),
    ("b.terms_ok", "I agree", "मैं सहमत हूँ", "मी सहमत आहे"), ("b.skip", "Skip", "छोड़ें", "वगळा"),
    ("b.dont_know", "Don't know", "पता नहीं", "माहीत नाही"), ("b.save", "Save", "सेव करें", "सेव्ह करा"), ("b.cancel", "Cancel", "रद्द", "रद्द"),
    ("seal.contact2", "Rubber seals", "रबर सील", "रबर सील"), ("seal.shield2", "Metal shields", "मेटल शील्ड", "मेटल शील्ड"),
    ("seal.open", "Open", "खुला", "उघडा")]:
    k(key, en, hi, mr)

# alerts to holders
k("alert.head", "{urgency}: {part} x{qty}, near {area}.", "{urgency}: {part} x{qty}, {area} के पास।", "{urgency}: {part} x{qty}, {area} जवळ.")
k("alert.you_have", "You may have it: {have} ({ago}).", "आपके पास हो सकता है: {have} ({ago})।", "तुमच्याकडे असू शकते: {have} ({ago}).")
k("alert.you_have_tier", "Your {have} ({ago}) is {tier}: {reasons}.", "आपका {have} ({ago}) {tier} है: {reasons}।", "तुमचे {have} ({ago}) {tier} आहे: {reasons}.")
k("alert.may_have", "Stock record is old, please check the shelf.", "स्टॉक रिकॉर्ड पुराना है, कृपया रैक देखें।", "स्टॉक नोंद जुनी आहे, कृपया रॅक तपासा.")
k("alert.dealer", "You deal in this category. Do you stock it?", "आप यह सामान रखते हैं। क्या स्टॉक में है?", "तुम्ही हा माल ठेवता. स्टॉकमध्ये आहे का?")
k("alert.repair", "No stock found nearby. Can you repair the old part or make one?", "पास में स्टॉक नहीं मिला। क्या पुराना पार्ट रिपेयर कर सकते हैं या बना सकते हैं?", "जवळ स्टॉक मिळाला नाही. जुना पार्ट दुरुस्त करू शकता किंवा बनवू शकता का?")
k("alert.off_hours", "Sent outside your working hours. Reply when you can.", "आपके काम के समय के बाहर भेजा। जब हो सके जवाब दें।", "तुमच्या कामाच्या वेळेबाहेर पाठवले. जमेल तेव्हा उत्तर द्या.")
k("alert.blind", "The requester's name is shared only after you say yes.", "आपके हाँ कहने के बाद ही मांगने वाले का नाम दिखेगा।", "तुम्ही होय म्हटल्यावरच मागणाऱ्याचे नाव दिसेल.")
k("alert.full", "{body}", "{body}", "{body}")
k("alert.already_sourced", "Thanks! This part has already been sourced.", "धन्यवाद! यह पार्ट मिल चुका है।", "धन्यवाद! हा पार्ट मिळाला आहे.")
k("alert.already_replied", "You have already replied to this one.", "आप इसका जवाब दे चुके हैं।", "तुम्ही याला आधीच उत्तर दिले आहे.")
k("alert.thanks_no", "Thanks. We marked it as not in stock.", "धन्यवाद। हमने इसे स्टॉक में नहीं माना।", "धन्यवाद. आम्ही ते स्टॉकमध्ये नाही असे नोंदवले.")
k("alert.ask_equiv_part", "Which part do you have? Type its number, e.g. 6205 DDU C3.", "आपके पास कौन सा पार्ट है? नंबर लिखें, जैसे 6205 DDU C3।", "तुमच्याकडे कोणता पार्ट आहे? नंबर लिहा, उदा. 6205 DDU C3.")
k("alert.equiv_none", "{part} does not fit this request, so we did not offer it.", "{part} इस मांग के लिए फिट नहीं है, इसलिए ऑफर नहीं किया।", "{part} या मागणीसाठी बसत नाही, म्हणून ऑफर केले नाही.")
k("alert.cancelled", "The request for {part} was cancelled. Thanks.", "{part} की मांग रद्द हो गई। धन्यवाद।", "{part} ची मागणी रद्द झाली. धन्यवाद.")

# deals
k("deal.ask_type", "Great. How do you want to give it?", "बढ़िया। आप कैसे देंगे?", "छान. तुम्ही कसे देणार?")
k("deal.ask_price", "Price per piece in Rs? (type a number)", "प्रति पीस कीमत रुपये में? (नंबर लिखें)", "प्रति नग किंमत रुपयांत? (नंबर लिहा)")
k("deal.sell", "Sell, price on call", "बिक्री, कीमत फ़ोन पर", "विक्री, किंमत फोनवर")
k("deal.sell_price", "Sell at Rs {price} per piece", "बिक्री, Rs {price} प्रति पीस", "विक्री, Rs {price} प्रति नग")
k("deal.borrow", "Borrow now, return a new one by {date}", "अभी उधार, {date} तक नया लौटाएं", "आता उधार, {date} पर्यंत नवीन परत करा")
k("deal.tier_exact", "Exact match.", "बिल्कुल वही पार्ट।", "अगदी तोच पार्ट.")
k("deal.tier_other", "{tier}: {reasons}. Your engineer must confirm before use.", "{tier}: {reasons}। इस्तेमाल से पहले इंजीनियर पुष्टि करें।", "{tier}: {reasons}. वापरण्यापूर्वी इंजिनिअरने खात्री करावी.")
k("deal.offer", "Offer from {holder} ({km} km)\nContact: {contact}, {phone}\nPart: {part}\n{tier_line}\n{terms}", "{holder} से ऑफर ({km} km)\nसंपर्क: {contact}, {phone}\nपार्ट: {part}\n{tier_line}\n{terms}", "{holder} कडून ऑफर ({km} km)\nसंपर्क: {contact}, {phone}\nपार्ट: {part}\n{tier_line}\n{terms}")
k("deal.revealed", "Offer sent. Requester: {requester}, {contact}, {phone}.", "ऑफर भेजा। मांगने वाले: {requester}, {contact}, {phone}।", "ऑफर पाठवली. मागणारे: {requester}, {contact}, {phone}.")
k("deal.declined", "The requester chose another option. Thanks.", "मांगने वाले ने दूसरा विकल्प चुना। धन्यवाद।", "मागणाऱ्याने दुसरा पर्याय निवडला. धन्यवाद.")
k("deal.accepted_holder", "Accepted! Delivery challan {challan} drafted. Pickup, release approval and challan are all started.", "स्वीकार! डिलीवरी चालान {challan} तैयार। पिकअप, रिलीज़ मंज़ूरी और चालान तीनों शुरू।", "स्वीकारले! डिलिव्हरी चलन {challan} तयार. पिकअप, रिलीज मंजुरी आणि चलन तिन्ही सुरू.")
k("deal.approval_needed", "Approve release of {part} x{qty}?", "{part} x{qty} रिलीज़ मंज़ूर करें?", "{part} x{qty} रिलीज मंजूर करायचे?")
k("deal.accepted_requester", "Done. Send your runner to {holder} ({phone}). Pickup, approval and challan have started together.", "हो गया। अपना आदमी {holder} ({phone}) भेजें। पिकअप, मंज़ूरी और चालान साथ में शुरू।", "झाले. तुमचा माणूस {holder} ({phone}) कडे पाठवा. पिकअप, मंजुरी आणि चलन एकत्र सुरू.")
k("offer.already", "This offer is no longer open.", "यह ऑफर अब खुला नहीं है।", "ही ऑफर आता उघडी नाही.")
k("offer.declined_continue", "OK, we keep asking other holders.", "ठीक है, हम दूसरों से पूछते रहेंगे।", "ठीक आहे, आम्ही इतरांना विचारत राहू.")

# hand-off
k("ho.released", "Release approved by the holder.", "देने वाले ने रिलीज़ मंज़ूर किया।", "देणाऱ्याने रिलीज मंजूर केले.")
k("ho.ok", "Noted.", "नोट किया।", "नोंद केली.")
k("ho.picked", "The part has been picked up.", "पार्ट उठा लिया गया है।", "पार्ट उचलला आहे.")
k("ho.delivered_holder", "Delivered. Thanks for helping a neighbour!", "पहुंच गया। पड़ोसी की मदद के लिए धन्यवाद!", "पोहोचले. शेजाऱ्याला मदत केल्याबद्दल धन्यवाद!")
k("ho.ask_restarted", "Tap when the line is running again.", "लाइन चालू होने पर दबाएं।", "लाइन पुन्हा सुरू झाल्यावर दाबा.")
k("ho.closed", "Closed. Part in hand in {hours}. Downtime saved: about {saved_h} h, Rs {saved}.", "बंद। पार्ट {hours} में मिला। बचा डाउनटाइम: लगभग {saved_h} घंटे, Rs {saved}।", "बंद. पार्ट {hours} मध्ये मिळाला. वाचलेला डाउनटाइम: सुमारे {saved_h} तास, Rs {saved}.")
k("ho.closed_holder", "The requester's line is running again. Thank you.", "मांगने वाले की लाइन फिर चालू है। धन्यवाद।", "मागणाऱ्याची लाइन पुन्हा सुरू आहे. धन्यवाद.")
k("ho.already", "Already recorded.", "पहले ही दर्ज है।", "आधीच नोंदवले आहे.")

# requests
k("req.wave_sent", "Asked {n} likely holders (round {wave}).", "{n} संभावित लोगों से पूछा (राउंड {wave})।", "{n} संभाव्य लोकांना विचारले (फेरी {wave}).")
k("req.off_hours", "It is outside working hours, so we ask 24x7 plants first. Others will see it when they open.", "अभी काम का समय नहीं है, इसलिए पहले 24x7 चलने वाले प्लांट से पूछ रहे हैं। बाकी खुलने पर देखेंगे।", "आता कामाची वेळ नाही, म्हणून आधी 24x7 चालणाऱ्या प्लांटना विचारत आहोत. इतर उघडल्यावर पाहतील.")
k("req.unfilled", "Nobody nearby has {part}. Try the OEM or an online seller (usually 2 to 5 days). We logged it so the cluster can pool this part.", "पास में किसी के पास {part} नहीं है। OEM या ऑनलाइन देखें (आमतौर पर 2 से 5 दिन)। हमने दर्ज किया ताकि क्लस्टर यह पार्ट रख सके।", "जवळ कोणाकडेही {part} नाही. OEM किंवा ऑनलाइन पहा (साधारण 2 ते 5 दिवस). क्लस्टरने हा पार्ट ठेवावा म्हणून नोंद केली.")
k("req.cancelled", "Request cancelled.", "मांग रद्द।", "मागणी रद्द.")
k("req.none_active", "You have no open requests.", "आपकी कोई खुली मांग नहीं है।", "तुमची कोणतीही उघडी मागणी नाही.")
k("req.status_list", "Your requests:\n{lines}", "आपकी मांगें:\n{lines}", "तुमच्या मागण्या:\n{lines}")

# need flow
k("start.welcome", "Welcome to Yantrasetu. Pick your language.", "Yantrasetu में स्वागत है। भाषा चुनें।", "Yantrasetu मध्ये स्वागत. भाषा निवडा.")
k("lang.pick", "Pick your language.", "भाषा चुनें।", "भाषा निवडा.")
k("lang.set", "Language updated.", "भाषा बदल दी।", "भाषा बदलली.")
k("terms.ask", "Before we start: equivalent parts must be checked by your engineer before use. Yantrasetu never substitutes a part on its own.", "शुरू करने से पहले: समकक्ष पार्ट इस्तेमाल से पहले आपके इंजीनियर जांचें। Yantrasetu खुद से कोई पार्ट नहीं बदलता।", "सुरू करण्यापूर्वी: समतुल्य पार्ट वापरण्यापूर्वी तुमच्या इंजिनिअरने तपासावा. Yantrasetu स्वतःहून पार्ट बदलत नाही.")
k("terms.ok", "Thanks. You are set up.", "धन्यवाद। आप तैयार हैं।", "धन्यवाद. तुम्ही तयार आहात.")
k("help", "Type the part you need, e.g. \"6205 2RS C3 urgent\", \"35 52 7 TC\" or \"B42\". Or send a photo of the markings.\n/vernier measure a bearing\n/stock add your stock\n/mystores see your stock\n/status your requests\n/lang language", "जो पार्ट चाहिए वह लिखें, जैसे \"6205 2RS C3 urgent\", \"35 52 7 TC\" या \"B42\"। या मार्किंग की फ़ोटो भेजें।\n/vernier बेयरिंग नापें\n/stock अपना स्टॉक जोड़ें\n/mystores अपना स्टॉक देखें\n/status आपकी मांगें\n/lang भाषा", "हवा असलेला पार्ट लिहा, उदा. \"6205 2RS C3 urgent\", \"35 52 7 TC\" किंवा \"B42\". किंवा मार्किंगचा फोटो पाठवा.\n/vernier बेअरिंग मोजा\n/stock तुमचा स्टॉक जोडा\n/mystores तुमचा स्टॉक पहा\n/status तुमच्या मागण्या\n/lang भाषा")
k("need.ask", "Which part do you need?", "कौन सा पार्ट चाहिए?", "कोणता पार्ट हवा?")
k("need.confirm", "I read: {part}{notes}\nCorrect?", "मैंने पढ़ा: {part}{notes}\nसही है?", "मी वाचले: {part}{notes}\nबरोबर आहे?")
k("need.ask_qty", "How many?", "कितने चाहिए?", "किती हवे?")
k("need.ask_urgency", "How urgent?", "कितना ज़रूरी है?", "किती तातडीचे?")
k("need.searching", "Searching nearby for {part} x{qty}...", "{part} x{qty} पास में ढूंढ रहे हैं...", "{part} x{qty} जवळ शोधत आहोत...")
k("need.edit", "OK. Type the part number again, or measure it.", "ठीक है। पार्ट नंबर फिर से लिखें, या नापें।", "ठीक आहे. पार्ट नंबर पुन्हा लिहा, किंवा मोजा.")
k("q.what_part", "I could not identify a part. Type the number printed on it (e.g. 6205 2RS), the size (e.g. 35x52x7 oil seal), or measure it.", "पार्ट पहचान नहीं पाया। उस पर लिखा नंबर (जैसे 6205 2RS), साइज़ (जैसे 35x52x7 ऑइल सील) लिखें, या नापें।", "पार्ट ओळखता आला नाही. त्यावरील नंबर (उदा. 6205 2RS), साइज (उदा. 35x52x7 ऑइल सील) लिहा, किंवा मोजा.")
k("q.unknown_designation", "{d} is not in our size table, so I will not guess. Check the number or measure the part.", "{d} हमारी साइज़ टेबल में नहीं है, इसलिए अंदाज़ा नहीं लगाएंगे। नंबर जांचें या पार्ट नापें।", "{d} आमच्या साइज टेबलमध्ये नाही, म्हणून अंदाज लावणार नाही. नंबर तपासा किंवा पार्ट मोजा.")
k("q.bearing_or_seal", "Is it a bearing or an oil seal?", "यह बेयरिंग है या ऑइल सील?", "हे बेअरिंग आहे की ऑइल सील?")
k("q.confirm_seal", "Is this an oil seal? Pick to confirm.", "क्या यह ऑइल सील है? पुष्टि के लिए चुनें।", "हे ऑइल सील आहे का? खात्रीसाठी निवडा.")
k("q.ask_width", "More than one standard size fits. Measure the width, or pick one:", "एक से ज़्यादा साइज़ फिट हैं। चौड़ाई नापें, या एक चुनें:", "एकापेक्षा जास्त साइज बसतात. रुंदी मोजा, किंवा एक निवडा:")
k("q.which_part", "I found more than one part. Which one?", "एक से ज़्यादा पार्ट मिले। कौन सा?", "एकापेक्षा जास्त पार्ट मिळाले. कोणता?")
k("q.no_standard_size", "These sizes do not match a standard bearing. Re-measure, or check the number.", "यह साइज़ किसी स्टैंडर्ड बेयरिंग से मेल नहीं खाता। फिर से नापें।", "हा साइज कोणत्याही स्टँडर्ड बेअरिंगशी जुळत नाही. पुन्हा मोजा.")

# joining
k("join.welcome", "Welcome to Yantrasetu. What is your unit or shop called? (e.g. Gear unit G-4)", "Yantrasetu में स्वागत है। आपकी यूनिट या दुकान का नाम क्या है? (जैसे Gear unit G-4)", "Yantrasetu मध्ये स्वागत. तुमच्या युनिट किंवा दुकानाचे नाव काय? (उदा. Gear unit G-4)")
k("join.ask_name", "Please type the name of your unit or shop.", "कृपया अपनी यूनिट या दुकान का नाम लिखें।", "कृपया तुमच्या युनिट किंवा दुकानाचे नाव लिहा.")
k("join.ask_type", "What kind of member are you?", "आप किस तरह के सदस्य हैं?", "तुम्ही कोणत्या प्रकारचे सदस्य आहात?")
k("join.ask_area", "Which area?", "कौन सा इलाका?", "कोणता भाग?")
k("join.done", "Registered: {name}. The association will verify you; until then you can ask and reply as usual.", "रजिस्टर हुआ: {name}। एसोसिएशन आपकी पुष्टि करेगा; तब तक आप सामान्य रूप से पूछ और जवाब दे सकते हैं।", "नोंदणी झाली: {name}. असोसिएशन तुमची खात्री करेल; तोपर्यंत तुम्ही नेहमीप्रमाणे विचारू आणि उत्तर देऊ शकता.")
k("mt.factory", "Factory", "फ़ैक्टरी", "कारखाना")
k("mt.dealer", "Dealer", "डीलर", "डीलर")
k("mt.repair", "Repair / machining shop", "रिपेयर / मशीनिंग दुकान", "दुरुस्ती / मशीनिंग दुकान")

# vernier
k("v.ask_id", "Inner diameter (bore) in mm?", "अंदर का व्यास (बोर) mm में?", "आतला व्यास (बोअर) mm मध्ये?")
k("v.ask_od", "Outer diameter in mm?", "बाहर का व्यास mm में?", "बाहेरचा व्यास mm मध्ये?")
k("v.ask_w", "Width in mm?", "चौड़ाई mm में?", "रुंदी mm मध्ये?")
k("v.ask_seal", "Sides: rubber seals, metal shields or open?", "साइड: रबर सील, मेटल शील्ड या खुला?", "बाजू: रबर सील, मेटल शील्ड की उघडे?")
k("v.bad_number", "Please type a number in mm, e.g. 25.", "कृपया mm में नंबर लिखें, जैसे 25।", "कृपया mm मध्ये नंबर लिहा, उदा. 25.")
k("v.od_smaller", "Outer diameter must be bigger than the bore.", "बाहर का व्यास बोर से बड़ा होना चाहिए।", "बाहेरचा व्यास बोअरपेक्षा मोठा असावा.")
k("v.no_match", "{id} x {od} x {w} mm does not match a standard size. Re-measure, or send a photo of the markings.", "{id} x {od} x {w} mm किसी स्टैंडर्ड साइज़ से मेल नहीं खाता। फिर से नापें, या मार्किंग की फ़ोटो भेजें।", "{id} x {od} x {w} mm कोणत्याही स्टँडर्ड साइजशी जुळत नाही. पुन्हा मोजा, किंवा मार्किंगचा फोटो पाठवा.")
k("v.snapped", "Measured {measured} mm. Nearest standard: {part}.", "नापा {measured} mm। सबसे नज़दीकी स्टैंडर्ड: {part}।", "मोजले {measured} mm. जवळचा स्टँडर्ड: {part}.")

# photos
k("photo.read", "From the photo I read: \"{text}\"", "फ़ोटो से पढ़ा: \"{text}\"", "फोटोतून वाचले: \"{text}\"")
k("photo.unreadable", "I could not read a valid part number in the photo. Type it, or measure the part.", "फ़ोटो में सही पार्ट नंबर नहीं पढ़ पाया। नंबर लिखें, या नापें।", "फोटोत योग्य पार्ट नंबर वाचता आला नाही. नंबर लिहा, किंवा मोजा.")

# stock
k("stock.ask", "Send your stock, one item per line or comma separated, e.g.\n6205 2RS x4, B42 x2, 35 52 7 TC x10", "अपना स्टॉक भेजें, हर लाइन में एक, या कॉमा से अलग, जैसे\n6205 2RS x4, B42 x2, 35 52 7 TC x10", "तुमचा स्टॉक पाठवा, प्रत्येक ओळीत एक किंवा कॉमाने वेगळे, उदा.\n6205 2RS x4, B42 x2, 35 52 7 TC x10")
k("stock.echo", "I read:\n{lines}\nSave the OK lines? Lines marked ?? go to review.", "मैंने पढ़ा:\n{lines}\nOK लाइनें सेव करें? ?? वाली लाइनें जांच में जाएंगी।", "मी वाचले:\n{lines}\nOK ओळी सेव्ह करायच्या? ?? असलेल्या ओळी तपासणीत जातील.")
k("stock.saved", "Saved {n} lines. {r} need review in the app or web.", "{n} लाइनें सेव। {r} को ऐप या वेब में जांचना है।", "{n} ओळी सेव्ह. {r} ॲप किंवा वेबमध्ये तपासायच्या आहेत.")
k("stock.discarded", "Discarded.", "हटा दिया।", "काढून टाकले.")
k("stores.list", "Your stock ({n} lines; * = not confirmed for 90+ days):\n{lines}", "आपका स्टॉक ({n} लाइनें; * = 90+ दिन से पुष्टि नहीं):\n{lines}", "तुमचा स्टॉक ({n} ओळी; * = 90+ दिवस खात्री नाही):\n{lines}")
for code, en, hi, mr in [("no_match", "not recognised", "पहचाना नहीं", "ओळखले नाही"), ("ambiguous", "more than one match", "एक से ज़्यादा मेल", "एकापेक्षा जास्त जुळणी"),
                         ("unit_set", "unit is set/pair, check pieces", "यूनिट सेट/जोड़ी है, पीस जांचें", "युनिट सेट/जोडी आहे, नग तपासा"), ("qty_missing", "quantity missing", "मात्रा नहीं", "संख्या नाही"),
                         ("confirm_seal", "oil seal? confirm", "ऑइल सील? पुष्टि करें", "ऑइल सील? खात्री करा"), ("bearing_or_seal", "bearing or seal?", "बेयरिंग या सील?", "बेअरिंग की सील?"),
                         ("ask_width", "size unclear", "साइज़ साफ़ नहीं", "साइज स्पष्ट नाही"), ("which_part", "more than one part", "एक से ज़्यादा पार्ट", "एकापेक्षा जास्त पार्ट"),
                         ("review", "needs review", "जांच ज़रूरी", "तपासणी आवश्यक")]:
    k(f"review.{code}", en, hi, mr)

# errors
for code, en, hi, mr in [("not_found", "That item was not found.", "वह आइटम नहीं मिला।", "ते आयटम मिळाले नाही."),
                         ("bad_reply", "Unknown reply.", "अनजान जवाब।", "अज्ञात उत्तर."), ("not_active", "This deal is not active.", "यह डील सक्रिय नहीं है।", "हा व्यवहार सक्रिय नाही."),
                         ("bad_step", "That step is not available now.", "यह कदम अभी उपलब्ध नहीं।", "ही पायरी आता उपलब्ध नाही."),
                         ("not_delivered", "Mark the part as received first.", "पहले पार्ट मिलने का बटन दबाएं।", "आधी पार्ट मिळाल्याचे बटण दाबा."),
                         ("already_closed", "This request is already closed.", "यह मांग पहले ही बंद है।", "ही मागणी आधीच बंद आहे."),
                         ("bad_type", "Unknown deal type.", "अनजान डील प्रकार।", "अज्ञात व्यवहार प्रकार.")]:
    k(f"err.{code}", en, hi, mr)

out = Path(__file__).resolve().parents[1] / "yantrasetu" / "convo" / "i18n"
out.mkdir(parents=True, exist_ok=True)
BRAND = {"en": "Yantrasetu", "hi": "यंत्रसेतु", "mr": "यंत्रसेतु"}  # brand in the reader's script
for i, lang in enumerate(("en", "hi", "mr")):
    strings = {key: v[i].replace("Yantrasetu", BRAND[lang]).replace("यंत्रसेतु मध्ये", "यंत्रसेतुमध्ये") for key, v in sorted(S.items())}
    (out / f"{lang}.json").write_text(json.dumps(strings, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(len(S), "keys")
