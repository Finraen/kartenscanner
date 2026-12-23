/** Halteplatte für andere Handys: Maße eingeben, passende STL-Datei speichern. */
import { useState } from "react";
import { errText } from "../api";
import { t } from "../i18n";
import { Dialog, Icon } from "../components/ui";

const FIELDS = [
  ["length", t("Länge des Handys", "Phone length"), 155], ["width", t("Breite des Handys", "Phone width"), 75.5],
  ["lens_left", t("Linse: Abstand von links", "Lens: distance from the left"), 20.75], ["lens_top", t("Linse: Abstand von oben", "Lens: distance from the top"), 26.5],
  ["bump_left", t("Kamerablock: Abstand von links", "Camera bump: distance from the left"), 2.75], ["bump_top", t("Kamerablock: Abstand von oben", "Camera bump: distance from the top"), 3.5],
  ["bump_w", t("Kamerablock: Breite", "Camera bump: width"), 70], ["bump_h", t("Kamerablock: Höhe", "Camera bump: height"), 46.5],
] as const;
type Key = typeof FIELDS[number][0];

export function HolderDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [v, setV] = useState(() => Object.fromEntries(FIELDS.map(([k, , d]) => [k, String(d).replace(".", t(",", "."))])) as Record<Key, string>);
  const [err, setErr] = useState(""), [busy, setBusy] = useState(false);
  const n = Object.fromEntries(FIELDS.map(([k]) => [k, Number(v[k].replace(",", ".")) || 0])) as Record<Key, number>;
  const save = async (part: string) => {
    setBusy(true); setErr("");
    try {
      const r = await fetch(`/api/holder/${part}.stl?${new URLSearchParams(Object.entries(n).map(([k, x]) => [k, String(x)]))}`);
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? t("Fehler", "Error"));
      const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(await r.blob()), download: `kartenscanner-${part}.stl` });
      a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000);
    } catch (e) { setErr(errText(e)); }
    setBusy(false);
  };
  return (
    <Dialog open={open} onClose={onClose} label={t("Halterung für dein Handy", "Holder for your phone")}>
      <h2>{t("Halterung für dein Handy", "Holder for your phone")}</h2>
      <p>{t("Leg das Handy mit Hülle auf den Bildschirm und miss in Millimetern. Gemeint ist die Hauptkamera, meist die mit 1×. Vorgegeben ist ein iPhone 17 Pro mit Hülle.", "Lay the phone in its case face down and measure in millimeters. The main camera counts, usually the 1× one. The preset is an iPhone 17 Pro with a case.")}</p>
      <div className="holder">
        <svg viewBox={`-6 -6 ${Math.max(n.width, 40) + 12} ${Math.max(n.length, 80) + 12}`} role="img" aria-label={t("Handy von hinten mit deinen Maßen", "Phone from the back with your dimensions")}>
          <rect width={Math.max(0, n.width)} height={Math.max(0, n.length)} rx="9" fill="var(--cab-3)" />
          <rect x={n.bump_left} y={n.bump_top} width={Math.max(0, n.bump_w)} height={Math.max(0, n.bump_h)} rx="7" fill="var(--screen)" stroke="var(--teal)" />
          <circle cx={n.lens_left} cy={n.lens_top} r="6" fill="none" stroke="var(--yel)" strokeWidth="1.6" /><circle cx={n.lens_left} cy={n.lens_top} r="1.4" fill="var(--yel)" />
        </svg>
        <div className="holder-fields">{FIELDS.map(([k, label]) => <label key={k} className="sel"><span>{label}</span><input className="field" inputMode="decimal" value={v[k]} onChange={e => setV(o => ({ ...o, [k]: e.target.value }))} /></label>)}</div>
      </div>
      <p>{t("Nur die Platte hängt vom Handy ab, die anderen Teile sind für alle gleich. Die Säule brauchst du zweimal. Miss sorgfältig: Mit anderen Handys als dem iPhone 17 Pro ist die Platte noch nicht ausprobiert.", "Only the plate depends on the phone, the other parts are the same for everyone. You need two pillars. Measure carefully: the plate has not been tried with phones other than the iPhone 17 Pro.")}</p>
      {err && <div className="err" role="alert">{err}</div>}
      <div className="set-row">
        <button className="btn primary" disabled={busy} onClick={() => save("platte")}><Icon name="down" />{t("Platte speichern", "Save plate")}</button>
        <button className="btn" disabled={busy} onClick={() => save("unterteil")}>{t("Unterteil", "Base")}</button>
        <button className="btn" disabled={busy} onClick={() => save("saeule")}>{t("Säule", "Pillar")}</button>
        <button className="btn" disabled={busy} onClick={() => save("einsatz")}>{t("Einsatz ohne Hülle", "Insert for unsleeved cards")}</button>
      </div>
      <div className="actions"><button className="btn ghost" onClick={onClose}>{t("Zurück", "Back")}</button></div>
    </Dialog>
  );
}
