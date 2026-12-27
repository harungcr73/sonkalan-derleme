#!/usr/bin/env python3
"""App Store Connect mağaza bilgileri: metin, görsel, video, fiyat, yaş, ürünler, inceleme.

Kullanım: python3 asc_publish.py <adım> [adım...]
Adımlar: durum metin yas fiyat gorsel video urun inceleme derleme gonder
Ortam: ASC_KEY_PATH, ASC_KEY_ID, ASC_ISSUER_ID, BUNDLE_ID, ASSETS (görsel klasörü)
"""
import glob, hashlib, json, os, sys, time, traceback

import jwt, requests

HOST = "https://api.appstoreconnect.apple.com"
VERSION = "1.1.0"
WN = {
    "tr": "Yeni: Öldüğün turdan devam et ya da tur paranı ikiye katla. İkisi de isteğe bağlı kısa bir reklamla. Turların arasında ara sıra reklam çıkar.",
    "en-US": "New: continue from the round where you died, or double your round money. Both are optional and use a short ad. An ad may also appear between rounds now and then.",
    "es-ES": "Novedad: sigue desde la ronda en la que moriste o duplica el dinero de la ronda. Ambas opciones son voluntarias y usan un anuncio corto. A veces puede salir un anuncio entre rondas.",
    "pt-BR": "Novidade: continue da rodada em que você morreu ou dobre o dinheiro da rodada. As duas opções são voluntárias e usam um anúncio curto. Às vezes pode aparecer um anúncio entre as rodadas.",
    "fr-FR": "Nouveau : reprends à la manche où tu es mort ou double l’argent de la manche. Les deux sont facultatifs, avec une courte pub. Une pub peut parfois apparaître entre les manches.",
    "de-DE": "Neu: Mach in der Runde weiter, in der du gestorben bist, oder verdopple dein Rundengeld. Beides ist freiwillig und zeigt eine kurze Werbung. Zwischen den Runden kann gelegentlich Werbung erscheinen.",
    "ru": "Новое: продолжайте с раунда, в котором погибли, или удвойте деньги за раунд. И то и другое по желанию, за короткую рекламу. Иногда реклама появляется между раундами.",
    "ar-SA": "جديد: أكمل من الجولة التي مت فيها أو ضاعف مال الجولة. كلاهما اختياري مقابل إعلان قصير. قد يظهر إعلان أحيانًا بين الجولات.",
    "hi": "नया: जिस राउंड में मरे वहीं से जारी रखें या राउंड का पैसा दोगुना करें। दोनों वैकल्पिक हैं और एक छोटे विज्ञापन के साथ मिलते हैं। राउंड के बीच कभी-कभी विज्ञापन आ सकता है।",
    "id": "Baru: lanjutkan dari ronde tempat kamu mati atau gandakan uang ronde. Keduanya opsional dengan iklan singkat. Iklan kadang muncul di antara ronde.",
    "zh-Hans": "新增：可从阵亡的回合继续，或将本回合奖金翻倍。两者均为自愿，需观看一段短广告。回合之间偶尔会出现广告。",
    "ja": "新機能：倒れたラウンドから続ける、またはラウンドの賞金を2倍にできます。どちらも任意で、短い広告を見て利用します。ラウンドの合間に広告が表示されることがあります。",
}
BUNDLE = os.environ["BUNDLE_ID"]
ASSETS = os.environ.get("ASSETS", "assets")
SITE = "https://sonkalan.vercel.app/"
URL = SITE + "gizlilik/"  # gizlilik
SUPPORT = SITE + "destek/"
_tok = [0, ""]


def token():
    if time.time() - _tok[0] > 600:
        now = int(time.time())
        _tok[:] = [now, jwt.encode({"iss": os.environ["ASC_ISSUER_ID"], "iat": now, "exp": now + 1100, "aud": "appstoreconnect-v1"},
                                   open(os.environ["ASC_KEY_PATH"]).read(), algorithm="ES256",
                                   headers={"kid": os.environ["ASC_KEY_ID"], "typ": "JWT"})]
    return _tok[1]


class Hata(Exception):
    pass


def call(m, path, body=None, ok404=False):
    for i in range(4):
        r = requests.request(m, path if path.startswith("http") else HOST + path, json=body,
                             headers={"Authorization": "Bearer " + token()}, timeout=90)
        if r.status_code in (429, 500, 502, 503):
            time.sleep(5 * (i + 1))
            continue
        break
    if r.status_code == 404 and ok404:
        return None
    if r.status_code >= 300:
        try:
            msg = " | ".join("%s: %s (%s)" % (e.get("code"), e.get("detail"), (e.get("source") or {}).get("pointer", "")) for e in r.json()["errors"])
            assoc = [e.get("meta", {}).get("associatedErrors") for e in r.json()["errors"] if e.get("meta")]
            if any(assoc):
                msg += " " + json.dumps(assoc)[:3000]
        except Exception:
            msg = r.text[:600]
        raise Hata("%s %s -> %s %s" % (m, path, r.status_code, msg))
    return r.json() if r.text else {}


def get(path):
    out, nxt = [], path
    while nxt:
        j = call("GET", nxt)
        d = j["data"]
        out += d if isinstance(d, list) else [d]
        nxt = j.get("links", {}).get("next")
    return out


def rel(t, i):
    return {"data": {"type": t, "id": i}}


def create(path, typ, attrs=None, rels=None):
    d = {"type": typ}
    if attrs:
        d["attributes"] = attrs
    if rels:
        d["relationships"] = rels
    return call("POST", path, {"data": d})["data"]


def patch(path, typ, i, attrs=None, rels=None):
    d = {"type": typ, "id": i}
    if attrs:
        d["attributes"] = attrs
    if rels:
        d["relationships"] = rels
    return call("PATCH", path, {"data": d})


def dene(ad, fn, *a):
    try:
        r = fn(*a)
        print("  TAMAM", ad)
        return r
    except Hata as e:
        print("  HATA ", ad, "=>", e)
        return None


# ---------------------------------------------------------------- metinler
L = json.load(open("listing.json", encoding="utf-8"))  # dil -> ad, alt başlık, açıklama, anahtar kelimeler, tanıtım


def app():
    a = get("/v1/apps?filter[bundleId]=%s" % BUNDLE)
    return a[0]


EDIT = ("PREPARE_FOR_SUBMISSION", "DEVELOPER_REJECTED", "REJECTED", "METADATA_REJECTED", "READY_FOR_REVIEW", "INVALID_BINARY")


def version(a):
    for v in get("/v1/apps/%s/appStoreVersions?filter[platform]=IOS&limit=10" % a["id"]):
        s = v["attributes"].get("appVersionState") or v["attributes"].get("appStoreState")
        if s in EDIT:
            return v
    return create("/v1/appStoreVersions", "appStoreVersions", {"platform": "IOS", "versionString": VERSION}, {"app": rel("apps", a["id"])})


def info(a):
    for i in get("/v1/apps/%s/appInfos" % a["id"]):
        if (i["attributes"].get("state") or i["attributes"].get("appStoreState")) in EDIT:
            return i
    return get("/v1/apps/%s/appInfos" % a["id"])[0]


def durum(a):
    print("UYGULAMA", a["id"], a["attributes"]["name"], a["attributes"]["primaryLocale"], "icerik haklari:", a["attributes"].get("contentRightsDeclaration"))
    for v in get("/v1/apps/%s/appStoreVersions" % a["id"]):
        print("SURUM", v["id"], {k: v["attributes"].get(k) for k in ("versionString", "appVersionState", "appStoreState", "releaseType", "copyright")})
        for l in get("/v1/appStoreVersions/%s/appStoreVersionLocalizations" % v["id"]):
            sets = get("/v1/appStoreVersionLocalizations/%s/appScreenshotSets" % l["id"])
            pv = get("/v1/appStoreVersionLocalizations/%s/appPreviewSets" % l["id"])
            print("  DIL", l["attributes"]["locale"], len(l["attributes"].get("description") or ""), "ekran:",
                  {s["attributes"]["screenshotDisplayType"]: [x["attributes"]["assetDeliveryState"]["state"] for x in get("/v1/appScreenshotSets/%s/appScreenshots" % s["id"])] for s in sets},
                  "video:", {s["attributes"]["previewType"]: [x["attributes"]["assetDeliveryState"]["state"] for x in get("/v1/appPreviewSets/%s/appPreviews" % s["id"])] for s in pv})
        b = call("GET", "/v1/appStoreVersions/%s/build" % v["id"]).get("data")
        print("  SURUME BAGLI DERLEME", b and b["id"])
    for b in get("/v1/builds?filter[app]=%s&limit=5" % a["id"]):
        print("DERLEME", b["id"], {k: b["attributes"].get(k) for k in ("version", "processingState", "usesNonExemptEncryption", "uploadedDate")})
    for i in get("/v1/apps/%s/appInfos" % a["id"]):
        print("BILGI", i["id"], {k: i["attributes"].get(k) for k in ("state", "appStoreAgeRating", "australiaAgeRating", "brazilAgeRatingV2", "koreaAgeRating")})
    for p in get("/v1/apps/%s/inAppPurchasesV2?limit=50" % a["id"]):
        print("URUN", p["id"], p["attributes"]["productId"], p["attributes"]["state"])
    for s in get("/v1/reviewSubmissions?filter[app]=%s&filter[platform]=IOS" % a["id"]):
        print("GONDERIM", s["id"], s["attributes"])


def adres(a):
    """Yalnız web adresleri. Yeni sürüm açmaz, incelemedekine dokunmaz."""
    for v in get("/v1/apps/%s/appStoreVersions?filter[platform]=IOS&limit=10" % a["id"]):
        s = v["attributes"].get("appVersionState") or v["attributes"].get("appStoreState")
        print("SURUM", v["attributes"]["versionString"], s)
        for l in get("/v1/appStoreVersions/%s/appStoreVersionLocalizations" % v["id"]):
            if s in EDIT:
                dene(l["attributes"]["locale"] + " adres", lambda: patch("/v1/appStoreVersionLocalizations/%s" % l["id"], "appStoreVersionLocalizations", l["id"], {"supportUrl": SUPPORT, "marketingUrl": SITE}))
        for l in get("/v1/appStoreVersions/%s/appStoreVersionLocalizations" % v["id"]):
            print("  ", l["attributes"]["locale"], l["attributes"].get("marketingUrl"), l["attributes"].get("supportUrl"))
    for i in get("/v1/apps/%s/appInfos" % a["id"]):
        s = i["attributes"].get("state") or i["attributes"].get("appStoreState")
        print("BILGI", s)
        for l in get("/v1/appInfos/%s/appInfoLocalizations" % i["id"]):
            if s in EDIT:
                dene(l["attributes"]["locale"] + " gizlilik", lambda: patch("/v1/appInfoLocalizations/%s" % l["id"], "appInfoLocalizations", l["id"], {"privacyPolicyUrl": URL}))
        for l in get("/v1/appInfos/%s/appInfoLocalizations" % i["id"]):
            print("  ", l["attributes"]["locale"], l["attributes"].get("privacyPolicyUrl"))


def surum(a):
    """Yeni sürümü açar, yalnız güncelleme notlarını yazar; diğer metinler önceki sürümden gelir."""
    v = version(a)
    dene("sürüm", lambda: patch("/v1/appStoreVersions/%s" % v["id"], "appStoreVersions", v["id"], {"versionString": VERSION, "releaseType": "AFTER_APPROVAL"}))
    for l in get("/v1/appStoreVersions/%s/appStoreVersionLocalizations" % v["id"]):
        loc = l["attributes"]["locale"]
        dene(loc + " not", lambda: patch("/v1/appStoreVersionLocalizations/%s" % l["id"], "appStoreVersionLocalizations", l["id"], {"whatsNew": WN[loc]}))


def metin(a):
    v = version(a)
    dene("sürüm", lambda: patch("/v1/appStoreVersions/%s" % v["id"], "appStoreVersions", v["id"],
                                {"versionString": VERSION, "copyright": "2026 CyberWeb Studio", "releaseType": "AFTER_APPROVAL"}))
    dene("içerik hakları", lambda: patch("/v1/apps/%s" % a["id"], "apps", a["id"], {"contentRightsDeclaration": "USES_THIRD_PARTY_CONTENT"}))
    i = info(a)
    dene("kategori", lambda: patch("/v1/appInfos/%s" % i["id"], "appInfos", i["id"], None, {
        "primaryCategory": rel("appCategories", "GAMES"), "primarySubcategoryOne": rel("appCategories", "GAMES_ACTION"),
        "primarySubcategoryTwo": rel("appCategories", "GAMES_STRATEGY")}))
    il = {x["attributes"]["locale"]: x["id"] for x in get("/v1/appInfos/%s/appInfoLocalizations" % i["id"])}
    vl = {x["attributes"]["locale"]: x["id"] for x in get("/v1/appStoreVersions/%s/appStoreVersionLocalizations" % v["id"])}
    for loc, (name, sub, desc, kw, promo) in L.items():
        at = {"name": name, "subtitle": sub, "privacyPolicyUrl": URL}
        assert len(name) <= 30 and len(sub) <= 30 and len(kw) <= 100 and len(promo) <= 170, loc
        if loc in il:
            dene(loc + " bilgi", lambda: patch("/v1/appInfoLocalizations/%s" % il[loc], "appInfoLocalizations", il[loc], at))
        else:
            r = dene(loc + " bilgi", lambda: create("/v1/appInfoLocalizations", "appInfoLocalizations", dict(at, locale=loc), {"appInfo": rel("appInfos", i["id"])}))
            if r is None:
                at["name"] = name.split(":")[0] + ": CyberWeb"
                dene(loc + " bilgi (yedek ad)", lambda: create("/v1/appInfoLocalizations", "appInfoLocalizations", dict(at, locale=loc), {"appInfo": rel("appInfos", i["id"])}))
        vt = {"description": desc, "keywords": kw, "promotionalText": promo, "supportUrl": SUPPORT, "marketingUrl": SITE}
        if VERSION != "1.4.0" and loc in WN:
            vt["whatsNew"] = WN[loc]
        if not vl.get(loc):
            vl = {x["attributes"]["locale"]: x["id"] for x in get("/v1/appStoreVersions/%s/appStoreVersionLocalizations" % v["id"])}
        if vl.get(loc):
            dene(loc + " metin", lambda: patch("/v1/appStoreVersionLocalizations/%s" % vl[loc], "appStoreVersionLocalizations", vl[loc], vt))
        else:
            dene(loc + " metin", lambda: create("/v1/appStoreVersionLocalizations", "appStoreVersionLocalizations", dict(vt, locale=loc), {"appStoreVersion": rel("appStoreVersions", v["id"])}))


def yas(a):
    i = info(a)
    d = call("GET", "/v1/appInfos/%s/ageRatingDeclaration" % i["id"])["data"]
    cur = d["attributes"]
    print("  mevcut", json.dumps(cur))
    want = {
        "violenceCartoonOrFantasy": "NONE", "violenceRealistic": "FREQUENT_OR_INTENSE", "violenceRealisticProlongedGraphicOrSadistic": "NONE",
        "horrorOrFearThemes": "INFREQUENT_OR_MILD", "gunsOrOtherWeapons": "FREQUENT_OR_INTENSE", "profanityOrCrudeHumor": "NONE", "matureOrSuggestiveThemes": "NONE",
        "sexualContentOrNudity": "NONE", "sexualContentGraphicAndNudity": "NONE", "alcoholTobaccoOrDrugUseOrReferences": "NONE", "medicalOrTreatmentInformation": "NONE",
        "gamblingSimulated": "NONE", "contests": "NONE", "gambling": False, "unrestrictedWebAccess": False, "lootBox": False, "messagingAndChat": False,
        "userGeneratedContent": False, "advertising": True, "healthOrWellnessTopics": False, "parentalControls": False, "ageAssurance": False, "socialMedia": False,
    }
    at = {k: v for k, v in want.items() if k in cur}
    for _ in range(6):
        try:
            patch("/v1/ageRatingDeclarations/%s" % d["id"], "ageRatingDeclarations", d["id"], at)
            print("  TAMAM yaş beyanı", at)
            for k in ("sharedLocation", "datingAndRelationships"):
                for v in (False, "NONE"):
                    try:
                        patch("/v1/ageRatingDeclarations/%s" % d["id"], "ageRatingDeclarations", d["id"], {k: v})
                        break
                    except Hata as e:
                        print("  deneme", k, v, str(e)[:300])
            print("  son", json.dumps(call("GET", "/v1/appInfos/%s/ageRatingDeclaration" % i["id"])["data"]["attributes"]))
            return
        except Hata as e:
            print("  HATA  yaş", e)
            import re
            m = re.findall(r"attribute '(\w+)' with this request", str(e))
            if not m:
                return
            for k in m:
                at[k] = False


def fiyat(a):
    pts = get("/v1/apps/%s/appPricePoints?filter[territory]=USA&limit=200" % a["id"])
    free = [p for p in pts if float(p["attributes"]["customerPrice"]) == 0][0]
    body = {"data": {"type": "appPriceSchedules", "relationships": {"app": rel("apps", a["id"]), "baseTerritory": rel("territories", "USA"),
            "manualPrices": {"data": [{"type": "appPrices", "id": "${p1}"}]}}},
            "included": [{"type": "appPrices", "id": "${p1}", "attributes": {"startDate": None}, "relationships": {"appPricePoint": rel("appPricePoints", free["id"])}}]}
    dene("ücretsiz", lambda: call("POST", "/v1/appPriceSchedules", body))
    ter = [t["id"] for t in get("/v1/territories?limit=200")]
    use = [t for t in ter if t not in ("CHN",)]
    av = call("GET", "/v1/apps/%s/appAvailabilityV2" % a["id"], ok404=True)
    if av and av.get("data"):
        print("  ülkeler zaten ayarlı")
        for t in get("/v2/appAvailabilities/%s/territoryAvailabilities?limit=200&include=territory" % av["data"]["id"]):
            tid = (t.get("relationships", {}).get("territory", {}).get("data") or {}).get("id")
            on = tid not in ("CHN",)
            if tid and t["attributes"]["available"] != on:
                dene("ülke " + tid, lambda: patch("/v1/territoryAvailabilities/%s" % t["id"], "territoryAvailabilities", t["id"], {"available": on}))
        return
    body = {"data": {"type": "appAvailabilities", "attributes": {"availableInNewTerritories": True}, "relationships": {"app": rel("apps", a["id"]),
            "territoryAvailabilities": {"data": [{"type": "territoryAvailabilities", "id": "${%s}" % t} for t in ter]}}},
            "included": [{"type": "territoryAvailabilities", "id": "${%s}" % t, "attributes": {"available": t in use}, "relationships": {"territory": rel("territories", t)}} for t in ter]}
    dene("ülkeler", lambda: call("POST", "/v2/appAvailabilities", body))


def upload(res, path, data, typ):
    for o in res["attributes"]["uploadOperations"]:
        h = {x["name"]: x["value"] for x in o["requestHeaders"]}
        r = requests.request(o["method"], o["url"], headers=h, data=data[o["offset"]:o["offset"] + o["length"]], timeout=300)
        if r.status_code >= 300:
            raise Hata("yükleme %s %s" % (r.status_code, r.text[:200]))
    return patch("%s/%s" % (path, res["id"]), typ, res["id"], {"uploaded": True, "sourceFileChecksum": hashlib.md5(data).hexdigest()})


def _medya(a, tur, setyolu, settip, alan, altyol, alttip, iliski, dosyalar, ek):
    v = version(a)
    for l in get("/v1/appStoreVersions/%s/appStoreVersionLocalizations" % v["id"]):
        loc = l["attributes"]["locale"]
        lang = {"pt-BR": "pt", "zh-Hans": "zh"}.get(loc, loc.split("-")[0])
        have = {s["attributes"][alan]: s["id"] for s in get("/v1/appStoreVersionLocalizations/%s/%s" % (l["id"], setyolu))}
        for kalip, dt in dosyalar:
            files = sorted(glob.glob("%s/%s" % (ASSETS, kalip % lang)))
            if not files:
                print("  dosya yok", kalip % lang)
                continue
            sid = have.get(dt) or create("/v1/" + setyolu, settip, {alan: dt}, {"appStoreVersionLocalization": rel("appStoreVersionLocalizations", l["id"])})["id"]
            for s in get("/v1/%s/%s/%s" % (setyolu, sid, altyol)):
                call("DELETE", "/v1/%s/%s" % (altyol, s["id"]))
            for f in files:
                data = open(f, "rb").read()

                def yap():
                    r = create("/v1/" + altyol, alttip, dict(ek, fileName=os.path.basename(f), fileSize=len(data)), {iliski: rel(settip, sid)})
                    upload(r, "/v1/" + altyol, data, alttip)
                dene("%s %s %s" % (loc, tur, os.path.basename(f)), yap)


def gorsel(a):
    _medya(a, "görsel", "appScreenshotSets", "appScreenshotSets", "screenshotDisplayType", "appScreenshots", "appScreenshots", "appScreenshotSet",
           (("iphone_%s_*.png", "APP_IPHONE_67"), ("ipad_%s_*.png", "APP_IPAD_PRO_3GEN_129")), {})


def video(a):
    _medya(a, "video", "appPreviewSets", "appPreviewSets", "previewType", "appPreviews", "appPreviews", "appPreviewSet",
           (("onizleme_%s.mp4", "IPHONE_67"),), {"mimeType": "video/mp4", "previewFrameTimeCode": "00:00:01:15"})


NOT = """1. Purpose: Son Kalan ("last one standing") is a single-player top-down stealth shooter. The player is the last soldier of a squad and must reach and defuse a bomb while up to five computer-controlled enemies guard the building. The core idea is sound: footsteps show as rings, and each beep of the bomb covers the player's own noise. There is shooting and some blood, drawn from above at a small size. Enemies are armed guards and, from round 9, a guard dog.

2. How to use: no setup, account or login. On first start tap PLAY and a four-step training explains the controls: drag to walk, drag further to run, tap with a second finger to shoot, stand on the bomb to defuse. The language follows the device (12 languages) and can be changed with the flag button on the menu.

3. Friend code: the Copy button puts a short text with a round code and the player's time on the clipboard. The WhatsApp button copies the same text and opens a wa.me link, where the player chooses whether and to whom to send it. The game itself has no server, chat or user profile. The friend types or pastes the code and plays the same round.

4. External services: from version 1.1.0 the game shows ads with Google AdMob (Google Mobile Ads SDK). Google's User Messaging Platform shows the consent form where it is required (EEA, UK, Switzerland), and the choice can be changed later in Settings. The app does not request App Tracking Transparency and does not access the IDFA. There are no analytics, accounts, payment providers or AI services. Progress is saved only on the device, and the game can be played without a connection.

5. Advertising: two optional rewarded ads and an occasional interstitial. After dying in round 2 or later, "Watch ad: continue round" restarts that round once per run. After winning a round, "Watch ad: +$" doubles the money of that round. A full-screen ad can appear only between rounds, at most once every 3 finished rounds and at least 2 minutes apart, never in the first 2 rounds, the training, the daily round or a friend's round. If no ad is available, the buttons are hidden and the game continues normally. In-App Purchase: none. The money in a run is earned by playing and has no real value.

6. Game code and drawings are our own. Fonts are under the SIL Open Font License; sound recordings and floor textures are public domain (CC0). The app works the same in all regions."""


def inceleme(a):
    v = version(a)
    src = None
    for o in get("/v1/apps?limit=50"):
        # hesap ortak: iletişim bilgisi yalnız kendi uygulamalarımızdan alınır
        if o["id"] == a["id"] or not o["attributes"]["bundleId"].startswith("com.cyberwebstudio."):
            continue
        for ov in get("/v1/apps/%s/appStoreVersions?limit=3" % o["id"]):
            d = call("GET", "/v1/appStoreVersions/%s/appStoreReviewDetail" % ov["id"], ok404=True)
            if d and d.get("data") and d["data"]["attributes"].get("contactPhone"):
                src = d["data"]["attributes"]
                break
        if src:
            break
    if not src:
        print("  HATA iletişim bilgisi başka uygulamada bulunamadı")
        return
    at = {k: src[k] for k in ("contactFirstName", "contactLastName", "contactPhone", "contactEmail")}
    at.update({"demoAccountRequired": False, "notes": NOT})
    d = call("GET", "/v1/appStoreVersions/%s/appStoreReviewDetail" % v["id"], ok404=True)
    # kayıtlar herkese açık: hata ayrıntısı iletişim bilgisi içerebilir, yazdırma
    try:
        if d and d.get("data"):
            patch("/v1/appStoreReviewDetails/%s" % d["data"]["id"], "appStoreReviewDetails", d["data"]["id"], at)
        else:
            create("/v1/appStoreReviewDetails", "appStoreReviewDetails", at, {"appStoreVersion": rel("appStoreVersions", v["id"])})
        print("  TAMAM inceleme bilgisi")
    except Hata:
        print("  HATA  inceleme bilgisi (ayrıntı gizlendi)")


def derleme(a):
    v = version(a)
    for t in range(60):
        bs = get("/v1/builds?filter[app]=%s&filter[preReleaseVersion.version]=%s&sort=-uploadedDate&limit=1" % (a["id"], VERSION))
        if bs and bs[0]["attributes"]["processingState"] == "VALID":
            break
        print("  derleme bekleniyor", bs and bs[0]["attributes"]["processingState"])
        time.sleep(30)
    else:
        raise Hata("derleme işlenmedi")
    b = bs[0]
    print("  derleme", b["attributes"]["version"], "şifreleme:", b["attributes"].get("usesNonExemptEncryption"))
    dene("derlemeyi bağla", lambda: call("PATCH", "/v1/appStoreVersions/%s/relationships/build" % v["id"], rel("builds", b["id"])))


def cek(a):
    """İncelemeyi bekleyen gönderimi geri çeker, sürüm düzenlenebilir olana kadar bekler."""
    for s in get("/v1/reviewSubmissions?filter[app]=%s&filter[platform]=IOS" % a["id"]):
        if s["attributes"]["state"] == "WAITING_FOR_REVIEW":
            patch("/v1/reviewSubmissions/%s" % s["id"], "reviewSubmissions", s["id"], {"canceled": True})
            print("  geri çekildi", s["id"])
    for _ in range(40):
        st = [v["attributes"].get("appVersionState") for v in get("/v1/apps/%s/appStoreVersions?filter[platform]=IOS&limit=10" % a["id"])]
        if any(x in EDIT for x in st):
            print("  düzenlenebilir", st)
            return
        time.sleep(10)
    print("  HATA sürüm düzenlenebilir olmadı", st)
    sys.exit(1)


def gonder(a):
    v = version(a)
    sub = None
    for s in get("/v1/reviewSubmissions?filter[app]=%s&filter[platform]=IOS" % a["id"]):
        if s["attributes"]["state"] in ("READY_FOR_REVIEW", "UNRESOLVED_ISSUES"):
            sub = s
    sub = sub or create("/v1/reviewSubmissions", "reviewSubmissions", {"platform": "IOS"}, {"app": rel("apps", a["id"])})
    items = get("/v1/reviewSubmissions/%s/items" % sub["id"])
    if not items:
        r = dene("sürümü ekle", lambda: create("/v1/reviewSubmissionItems", "reviewSubmissionItems", None, {"reviewSubmission": rel("reviewSubmissions", sub["id"]), "appStoreVersion": rel("appStoreVersions", v["id"])}))
        if r is None:
            return
    if "gonder-kesin" in sys.argv:
        dene("GÖNDER", lambda: patch("/v1/reviewSubmissions/%s" % sub["id"], "reviewSubmissions", sub["id"], {"submitted": True}))


if __name__ == "__main__":
    A = app()
    for step in sys.argv[1:]:
        if step == "gonder-kesin":
            continue
        print("=====", step)
        try:
            globals()[step](A)
        except Exception:
            traceback.print_exc(file=sys.stdout)
