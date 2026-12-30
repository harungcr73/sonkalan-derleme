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
    "tr": "Artık istersen reklam izleyip gecenin altınını 2'ye katlayabilirsin. Oyunda geceler arasında ara sıra reklam çıkıyor; internetsiz de oynanıyor.",
    "en-US": "You can now watch an ad, if you like, to double the gold you earned that night. The game shows occasional ads between nights and still plays offline.",
    "es-ES": "Ahora puedes ver un anuncio, si quieres, para duplicar el oro de la noche. Hay anuncios ocasionales entre noches y se sigue jugando sin conexión.",
    "pt-BR": "Agora você pode ver um anúncio, se quiser, para dobrar o ouro da noite. Há anúncios ocasionais entre as noites e o jogo ainda funciona offline.",
    "fr-FR": "Vous pouvez maintenant regarder une pub, si vous voulez, pour doubler l'or de la nuit. Quelques pubs apparaissent entre les nuits et le jeu reste jouable hors ligne.",
    "de-DE": "Du kannst jetzt auf Wunsch Werbung ansehen und das Gold der Nacht verdoppeln. Zwischen den Nächten erscheint gelegentlich Werbung, offline spielbar bleibt es.",
    "ru": "Теперь по желанию можно посмотреть рекламу и удвоить золото за ночь. Между ночами иногда бывает реклама, играть можно и без интернета.",
    "ar-SA": "يمكنك الآن مشاهدة إعلان إن أردت لمضاعفة ذهب الليلة. تظهر إعلانات من حين لآخر بين الليالي، وما زالت اللعبة تعمل دون إنترنت.",
    "hi": "अब चाहें तो विज्ञापन देखकर उस रात का सोना दोगुना करें। रातों के बीच कभी-कभी विज्ञापन आते हैं और गेम ऑफ़लाइन भी चलता है।",
    "id": "Kini kamu bisa menonton iklan, kalau mau, untuk menggandakan emas malam itu. Ada iklan sesekali di antara malam dan gim tetap bisa dimainkan offline.",
    "zh-Hans": "现在可以选择观看广告，让当晚的金币翻倍。夜晚之间会偶尔出现广告，仍可离线游玩。",
    "ja": "広告を見ると、その夜のゴールドを2倍にできるようになりました（任意）。夜の合間にときどき広告が表示されます。オフラインでも遊べます。",
}
BUNDLE = os.environ["BUNDLE_ID"]
ASSETS = os.environ.get("ASSETS", "assets")
KOK = "https://devuyanmasin.vercel.app/"


def web(loc, yol=""):
    """Site adresi: Türkçe kökte, diğer diller /en/ altında. yol: "", "destek/", "gizlilik/" """
    return KOK + ("" if loc == "tr" else "en/") + yol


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


YEDEK = {'tr': 'Dev Uyanmasın: Dev Köyü', 'en-US': "Don't Wake the Giant: Build", 'es-ES': '¡No despiertes al gigante!', 'pt-BR': 'Não Acorde o Gigante: Aldeia', 'fr-FR': 'Le géant dort : Village', 'de-DE': 'Weck den Riesen nicht: Bau', 'ru': 'Не буди великана: построй', 'ar-SA': 'لا توقظ العملاق: قريتي', 'hi': 'दानव को मत जगाओ: मेरा गाँव', 'id': 'Jangan Bangunkan Raksasa: Kota', 'zh-Hans': '别吵醒巨人：我的村庄', 'ja': '巨人を起こすな！ぼくの村'}  # ad alınmışsa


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
                dene(l["attributes"]["locale"] + " adres", lambda: patch("/v1/appStoreVersionLocalizations/%s" % l["id"], "appStoreVersionLocalizations", l["id"], {"supportUrl": web(l["attributes"]["locale"], "destek/"), "marketingUrl": web(l["attributes"]["locale"])}))
        for l in get("/v1/appStoreVersions/%s/appStoreVersionLocalizations" % v["id"]):
            print("  ", l["attributes"]["locale"], l["attributes"].get("marketingUrl"), l["attributes"].get("supportUrl"))
    for i in get("/v1/apps/%s/appInfos" % a["id"]):
        s = i["attributes"].get("state") or i["attributes"].get("appStoreState")
        print("BILGI", s)
        for l in get("/v1/appInfos/%s/appInfoLocalizations" % i["id"]):
            if s in EDIT:
                dene(l["attributes"]["locale"] + " gizlilik", lambda: patch("/v1/appInfoLocalizations/%s" % l["id"], "appInfoLocalizations", l["id"], {"privacyPolicyUrl": web(l["attributes"]["locale"], "gizlilik/")}))
        for l in get("/v1/appInfos/%s/appInfoLocalizations" % i["id"]):
            print("  ", l["attributes"]["locale"], l["attributes"].get("privacyPolicyUrl"))


def metin(a):
    v = version(a)
    dene("sürüm", lambda: patch("/v1/appStoreVersions/%s" % v["id"], "appStoreVersions", v["id"],
                                {"versionString": VERSION, "copyright": "2026 CyberWeb Studio", "releaseType": "AFTER_APPROVAL"}))
    dene("içerik hakları", lambda: patch("/v1/apps/%s" % a["id"], "apps", a["id"], {"contentRightsDeclaration": "USES_THIRD_PARTY_CONTENT"}))
    i = info(a)
    dene("kategori", lambda: patch("/v1/appInfos/%s" % i["id"], "appInfos", i["id"], None, {
        "primaryCategory": rel("appCategories", "GAMES"), "primarySubcategoryOne": rel("appCategories", "GAMES_STRATEGY"),
        "primarySubcategoryTwo": rel("appCategories", "GAMES_CASUAL")}))
    il = {x["attributes"]["locale"]: x["id"] for x in get("/v1/appInfos/%s/appInfoLocalizations" % i["id"])}
    vl = {x["attributes"]["locale"]: x["id"] for x in get("/v1/appStoreVersions/%s/appStoreVersionLocalizations" % v["id"])}
    for loc, (name, sub, desc, kw, promo) in L.items():
        at = {"name": name, "subtitle": sub, "privacyPolicyUrl": web(loc, "gizlilik/")}
        assert len(name) <= 30 and len(sub) <= 30 and len(kw) <= 100 and len(promo) <= 170, loc
        if loc in il:
            dene(loc + " bilgi", lambda: patch("/v1/appInfoLocalizations/%s" % il[loc], "appInfoLocalizations", il[loc], at))
        else:
            r = dene(loc + " bilgi", lambda: create("/v1/appInfoLocalizations", "appInfoLocalizations", dict(at, locale=loc), {"appInfo": rel("appInfos", i["id"])}))
            if r is None:
                at["name"] = YEDEK[loc]
                dene(loc + " bilgi (yedek ad)", lambda: create("/v1/appInfoLocalizations", "appInfoLocalizations", dict(at, locale=loc), {"appInfo": rel("appInfos", i["id"])}))
        vt = {"description": desc, "keywords": kw, "promotionalText": promo, "supportUrl": web(loc, "destek/"), "marketingUrl": web(loc)}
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
        "violenceCartoonOrFantasy": "INFREQUENT_OR_MILD", "violenceRealistic": "NONE", "violenceRealisticProlongedGraphicOrSadistic": "NONE",
        "horrorOrFearThemes": "NONE", "gunsOrOtherWeapons": "NONE", "profanityOrCrudeHumor": "NONE", "matureOrSuggestiveThemes": "NONE",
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


NOT = """1. Purpose: Dev Uyanmasın! ("Don't Wake the Giant!") is a single-player casual strategy game. The player builds a small village on the belly of a sleeping giant, earns gold and keeps the giant asleep until morning. The style is a cartoon: the giant may swallow a building or shake the village. No one is hurt, there is no blood and there are no weapons.

2. How to use: no setup, account or login. Tap PLAY and start night 1; a short tutorial shows what to do. Place buildings from the cards at the bottom, rub the red itchy spots, pop smoke before it reaches the nose and shoo the fly. A night takes about two minutes. The language follows the device (12 languages) and can be changed on the menu. The giants speak Turkish in every language; all on-screen text is translated.

3. Sharing: after a Daily Giant night, the share button copies a short score text and opens a wa.me link, where the player chooses whether and to whom to send it. The game itself has no server, chat or user profile.

4. External services: Google AdMob (Google Mobile Ads SDK) shows ads, and Google's User Messaging Platform shows the consent form where required (EEA/UK/CH). The app does not request App Tracking Transparency and does not access the IDFA. There are no analytics or AI services at run time and no server of our own. Progress is saved only on the device.

5. Advertising: an interstitial ad after every 3rd finished night (not in the first 3 nights, at least 2 minutes apart) and an optional rewarded ad on the result screen, WATCH AD, which doubles the gold of that night. In-App Purchase: none. Gold is earned by playing and cannot be bought.

6. Game code and drawings are our own. The giants' voices are synthetic, not recordings of real people. Fonts are under the SIL Open Font License; recorded sound effects are public domain (CC0). The app works the same in all regions."""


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


def kimlik():
    """Bundle ID yoksa kaydeder (uygulama kaydından önce gerekir)."""
    if any(b["attributes"]["identifier"] == BUNDLE for b in get("/v1/bundleIds?filter[identifier]=%s&limit=200" % BUNDLE)):
        print("  bundle id kayıtlı")
    else:
        dene("bundle id", lambda: create("/v1/bundleIds", "bundleIds", {"identifier": BUNDLE, "name": "Dev Uyanmasin", "platform": "IOS"}))


if __name__ == "__main__":
    if sys.argv[1:] == ["kimlik"]:
        kimlik()
        sys.exit()
    A = app()
    for step in sys.argv[1:]:
        if step == "gonder-kesin":
            continue
        print("=====", step)
        try:
            globals()[step](A)
        except Exception:
            traceback.print_exc(file=sys.stdout)
