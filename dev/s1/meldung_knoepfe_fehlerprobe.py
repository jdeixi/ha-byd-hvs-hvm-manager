"""Fehlerprobe für die Knöpfe und den Link in den Meldungen von Vollladen und Laden & Halten (Baustein 5).

  python3 dev/s1/meldung_knoepfe_fehlerprobe.py            alle Änderungen
  FP_TEIL=2/4 python3 dev/s1/meldung_knoepfe_fehlerprobe.py nur jede vierte, ab der dritten

Die Knöpfe selbst (was beim Drücken passiert) prüft knoepfe_fehlerprobe.py; hier geht es darum, welche Meldung welche
Knöpfe und welchen Link trägt (Prüfstände vollladen_s1.py und halten_s1.py).
"""
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fehlerprobe import probe  # noqa: E402

# (Datei, Prüfstand, alt, neu)
M = [
 # Link: aks vor „#“, „&“ bei vorhandenem „?“
 ("knoepfe_kern.py", "vollladen_s1.py", 'return u[0] + ("&" if "?" in u[0] else "?") + "aks=" + aks + ("#" + u[1] if len(u) > 1 else "")',
  'return link + ("&" if "?" in link else "?") + "aks=" + aks'),
 ("knoepfe_kern.py", "vollladen_s1.py", 'return u[0] + ("&" if "?" in u[0] else "?") + "aks=" + aks + ("#" + u[1] if len(u) > 1 else "")',
  'return u[0] + "?" + "aks=" + aks + ("#" + u[1] if len(u) > 1 else "")'),
 ("knoepfe_kern.py", "vollladen_s1.py", '    if not link:\n        return ""\n', '    if not link:\n        return "?aks=" + aks\n'),
 ("knoepfe_kern.py", "vollladen_s1.py", 'return ({"action": "URI", "title": KNOPF[sprache]["link"], "uri": url},) if url else ()',
  'return ({"action": "URI", "title": KNOPF[sprache]["link"], "uri": url},)'),
 ("knoepfe_kern.py", "vollladen_s1.py", 'return {"action": f"AKKU_VOLL_AUSSETZEN_{int(pruef_ts)}", "title": KNOPF[sprache]["voll"]}',
  'return {"action": f"AKKU_VOLL_AUSSETZEN_{int(pruef_ts) + 60}", "title": KNOPF[sprache]["voll"]}'),
 ("knoepfe_kern.py", "vollladen_s1.py", '"de": {"voll": "Heute nicht",', '"de": {"voll": "Nicht heute",'),
 ("knoepfe_kern.py", "vollladen_s1.py", '"en": {"voll": "Not tonight",', '"en": {"voll": "Not today",'),
 ("knoepfe_kern.py", "halten_s1.py", 'return {"action": f"AKKU_HALTEN_BEENDEN_{int(ts)}", "title": KNOPF[sprache]["halten"]}',
  'return {"action": f"AKKU_HALTEN_BEENDEN_{int(ts)}", "title": KNOPF[sprache]["link"]}'),
 ("knoepfe_kern.py", "halten_s1.py", '"en": {"voll": "Not tonight", "halten": "Stop now", "link": "Show in battery control"},',
  '"en": {"voll": "Not tonight", "halten": "Stop", "link": "Show in battery control"},'),
 # Vollladen
 ("vollladen_kern.py", "vollladen_s1.py", 'self.url = adresse(self.e.link, "full")', 'self.url = adresse(self.e.link, "hold")'),
 ("vollladen_kern.py", "vollladen_s1.py", 'return Meldung(anlass, titel, text, self.knoepfe if knoepfe is None else knoepfe, self.url)',
  'return Meldung(anlass, titel, text, self.knoepfe if knoepfe is None else knoepfe)'),
 ("vollladen_kern.py", "vollladen_s1.py", 'return Meldung(anlass, titel, text, self.knoepfe if knoepfe is None else knoepfe, self.url)',
  'return Meldung(anlass, titel, text, () if knoepfe is None else knoepfe, self.url)'),
 ("vollladen_kern.py", "vollladen_s1.py", '(knopf_voll(pruef_ts, self.sprache), *self.knoepfe))', '(*self.knoepfe, knopf_voll(pruef_ts, self.sprache)))'),
 ("vollladen_kern.py", "vollladen_s1.py", '(knopf_voll(pruef_ts, self.sprache), *self.knoepfe))', 'self.knoepfe)'),
 ("vollladen_kern.py", "vollladen_s1.py", '(knopf_voll(pruef_ts, self.sprache), *self.knoepfe))', '(knopf_voll(pruef_ts, "de"), *self.knoepfe))'),
 # Laden & Halten
 ("laden_halten_kern.py", "halten_s1.py", 'self.url = adresse(self.e.link, "hold")', 'self.url = adresse(self.e.link, "full")'),
 ("laden_halten_kern.py", "halten_s1.py", 'knoepfe = (knopf_halten(s.knopf_ts, self.sprache), *knopf_link(self.url, self.sprache)) if s is not None else ()',
  'knoepfe = (knopf_halten(s.knopf_ts, self.sprache),) if s is not None else ()'),
 ("laden_halten_kern.py", "halten_s1.py", 'knoepfe = (knopf_halten(s.knopf_ts, self.sprache), *knopf_link(self.url, self.sprache)) if s is not None else ()',
  'knoepfe = (knopf_halten(s.knopf_ts, self.sprache), *knopf_link(self.url, self.sprache))'),
 ("laden_halten_kern.py", "halten_s1.py", 'return Meldung(anlass, titel, text, knoepfe, self.url)', 'return Meldung(anlass, titel, text, knoepfe)'),
 ("laden_halten_kern.py", "halten_s1.py", 'knopf_ts=int(w.jetzt().timestamp()),', 'knopf_ts=int(bis_ts),'),
 ("laden_halten_kern.py", "halten_s1.py", 'hoch=t["r_hoch"].format(h=halten) if hoch else t["r_nicht_hoch"])\n        yield self._melde("halten" if ok else "fehler", t["titel"], text, s)',
  'hoch=t["r_hoch"].format(h=halten) if hoch else t["r_nicht_hoch"])\n        yield self._melde("halten" if ok else "fehler", t["titel"], text)'),
 ("laden_halten_kern.py", "halten_s1.py", 'if ok or a.id not in ("nachholen", "start"):\n            yield self._melde("halten" if ok else "fehler", t["titel"], text, s)',
  'if ok or a.id not in ("nachholen", "start"):\n            yield self._melde("halten" if ok else "fehler", t["titel"], text)'),
 ("laden_halten_kern.py", "halten_s1.py", 'begrenzt=begrenzt, warn=warnsatz), s)', 'begrenzt=begrenzt, warn=warnsatz))'),
 ("laden_halten_kern.py", "halten_s1.py", 'yield self._melde(anlass, t["titel"], text, s)', 'yield self._melde(anlass, t["titel"], text)'),
 ("laden_halten_kern.py", "halten_s1.py", 'bei=bei, begrenzt=begrenzt), s)', 'bei=bei, begrenzt=begrenzt))'),
 ("laden_halten_kern.py", "halten_s1.py", 'yield self._melde("fehler", t["titel_nicht"], hindernis.strip())',
  'yield self._melde("fehler", t["titel_nicht"], hindernis.strip(), s)'),
 ("laden_halten_kern.py", "halten_s1.py", 'yield self._melde("ende" if ok else "fehler", t["titel_ende"], text)',
  'yield self._melde("ende" if ok else "fehler", t["titel_ende"], text, s)'),
]


def _einzeln(datei, skript, aenderungen):
    return probe(datei, skript, aenderungen)


if __name__ == "__main__":
    teil = os.environ.get("FP_TEIL")
    liste = list(enumerate(M))
    if teil:
        k, n = (int(x) for x in teil.split("/"))
        liste = liste[k::n]
    ok = True
    gruppen = {}
    for _, (datei, skript, a, b) in liste:
        gruppen.setdefault((datei, skript), []).append((a, b))
    for (datei, skript), aenderungen in gruppen.items():
        print(f"== {datei} mit {skript}", flush=True)
        ok = _einzeln(datei, skript, aenderungen) and ok
    sys.exit(0 if ok else 1)
