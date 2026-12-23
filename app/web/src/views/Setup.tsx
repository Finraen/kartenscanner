/** Hilfe beim ersten Start: Sprache und Spiele, alte Daten, Handy koppeln, Rahmen, erste Karte. */
import { useEffect, useRef, useState } from "react";
import { api, shown, type ScanRow } from "../api";
import { go } from "../state";
import { t } from "../i18n";
import { Dialog, Icon, Pocket } from "../components/ui";
import { Choices, MoveIn, Online } from "./Settings";
import { HolderDialog } from "./Holder";
import { PairSteps, type Info } from "./Scan";

export function SetupDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [step, setStep] = useState(0), [info, setInfo] = useState<Info | null>(null), [card, setCard] = useState<ScanRow | null>(null), [holder, setHolder] = useState(false);
  const from = useRef<number | null>(null); // neueste Karte, bevor dieser Schritt begann: ein alter Scan zählt nicht als erste Karte
  useEffect(() => { if (open) { setStep(0); setCard(null); } }, [open]);
  useEffect(() => {
    if (!open || step < 2) return;
    from.current = null; setCard(null);
    const poll = () => { api<Info>("/api/scan/info").then(setInfo).catch(() => {}); if (step === 4) api<ScanRow[]>("/api/scan/session").then(r => { from.current ??= r[0]?.id ?? 0; setCard(r[0]?.id > from.current ? r[0] : null); }).catch(() => {}); };
    poll(); const timer = setInterval(poll, 1500); return () => clearInterval(timer);
  }, [open, step]);
  const head = useRef<HTMLHeadingElement>(null), was = useRef(0);
  useEffect(() => { if (was.current !== step) head.current?.focus(); was.current = step; }, [step]); // Vorlesen und Tastatur beginnen beim neuen Schritt oben
  const finish = () => { api("/api/settings", { method: "POST", body: { setup_done: true } }).catch(() => {}); onClose(); };
  const pages = [
    { title: t("Willkommen", "Welcome"), body: <><Choices open={open} /><Online open={open} /></> },
    { title: t("Hast du den Kartenscanner schon benutzt?", "Have you used Kartenscanner before?"), body: <><MoveIn /><p>{t("Wenn du neu anfängst, geh einfach weiter.", "If you are starting fresh, just continue.")}</p></> },
    { title: t("Handy koppeln", "Pair your phone"), body: info?.phone ? <p className="good" role="status">{t("Dein Handy ist verbunden.", "Your phone is connected.")}</p> : <PairSteps info={info} /> },
    { title: t("Handy ausrichten", "Position your phone"), body: <><ol className="steps">
      <li>{t("Leg das Handy in den Halter oder befestige es gut 17 cm über dem Tisch, Kamera nach unten.", "Put the phone in the holder or fix it about 17 cm above the table, camera facing down.")}</li>
      <li>{t("Leg eine Karte unter die Kamera. Auf dem Handy muss sie ganz im Rahmen liegen.", "Put a card under the camera. On the phone it has to sit completely inside the frame.")}</li>
      <li>{t("Passt der Rahmen nicht, tippe auf dem Handy auf das Zahnrad und dann auf „Rahmen finden“.", "If the frame does not fit, tap the gear on the phone, then “Find frame”.")}</li>
      <li>{t("Gleichmäßiges Licht hilft. Spiegelt die Hülle, dreh die Lampe zur Seite.", "Even light helps. If the sleeve reflects, turn the lamp to the side.")}</li></ol>
      <button className="btn" style={{ alignSelf: "start" }} onClick={() => setHolder(true)}><Icon name="down" />{t("Halterung zum Drucken", "Holder to 3D print")}</button></> },
    { title: t("Deine erste Karte", "Your first card"), body: card ? <div className="first"><Pocket card={card} /><p role="status">{t(`Erkannt: ${shown(card, card.lang === "DE")}. Unter „Scannen“ legst du die Karten in die Sammlung.`, `Recognized: ${shown(card, card.lang === "DE")}. Add your scans to the collection under “Scan”.`)}</p></div>
      : <p>{info?.ready ? t("Schieb eine Karte unter das Handy. Sobald sie ruhig liegt, erkennt die App sie von selbst.", "Slide a card under the phone. As soon as it lies still, the app recognizes it.") : t("Die Erkennung lädt noch einen Moment …", "Recognition is still loading …")}</p> },
  ];
  const p = pages[step], last = step === pages.length - 1;
  return (
    <>
    <Dialog open={open} onClose={onClose} label={t("Einrichtungshilfe", "Setup help")}>
      <div className="dots" role="img" aria-label={t(`Schritt ${step + 1} von ${pages.length}`, `Step ${step + 1} of ${pages.length}`)}>{pages.map((_, i) => <i key={i} className={i <= step ? "on" : ""} />)}</div>
      <h2 ref={head} tabIndex={-1}>{p.title}</h2>
      {p.body}
      <div className="actions">
        {step > 0 ? <button className="btn ghost" onClick={() => setStep(s => s - 1)}>{t("Zurück", "Back")}</button> : <button className="btn ghost" onClick={finish}>{t("Überspringen", "Skip")}</button>}
        {last ? <button className="btn primary" onClick={() => { finish(); go("#/scan"); }}><Icon name="check" />{t("Loslegen", "Get started")}</button> : <button className="btn primary" onClick={() => setStep(s => s + 1)}>{t("Weiter", "Next")}</button>}
      </div>
    </Dialog>
    <HolderDialog open={holder} onClose={() => setHolder(false)} />
    </>
  );
}
