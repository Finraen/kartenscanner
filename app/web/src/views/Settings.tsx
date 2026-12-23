import { useEffect, useState } from "react";
import { api, type Game } from "../api";
import { lang, locale, nCards, t } from "../i18n";
import { useApp, useData } from "../state";
import { Dialog, Icon, Tabs } from "../components/ui";
import { HolderDialog } from "./Holder";

export interface UpdateState { state: "aus" | "läuft" | "fertig" | "fehler"; step: string; done: number; total: number; new: number; date: string | null; new_version: { version: string; url: string } | null; version: string }
interface Copy { file: string; time: number; cards: number; decks: number }
interface Old { path: string; time: number; cards: number; decks: number }
const when = (s: number) => new Date(s * 1000).toLocaleString(locale, { dateStyle: "medium", timeStyle: "short" });

/** Sprache und Spiele: auch der erste Schritt der Einrichtungshilfe. */
export function Choices({ open }: { open: boolean }) {
  const { games, setGames, toast, fail } = useApp();
  return <>
    <h3>Sprache / Language</h3>
    <Tabs id="ui-lang" label="Sprache / Language" value={lang} options={[{ value: "de", label: "Deutsch" }, { value: "en", label: "English" }]}
      onChange={v => { if (v !== lang) api("/api/settings", { method: "POST", body: { lang: v } }).then(() => location.reload()).catch(fail); }} />
    <h3>{t("Spiele", "Games")}</h3>
    <p>{t("Welche Spiele sammelst du? Der Scanner erkennt nur diese und verwechselt sie dann seltener.", "Which games do you collect? The scanner only recognizes these, so it mixes them up less often.")}</p>
    <Tabs id="games-setting" label={t("Spiele", "Games")} value={games.join("+") as "mtg" | "dcg" | "mtg+dcg"}
      onChange={v => setGames(v.split("+") as Game[]).then(() => toast(t("Gespeichert", "Saved"))).catch(fail)}
      options={[{ value: "mtg", label: t("Nur Magic", "Magic only") }, { value: "dcg", label: t("Nur Digimon", "Digimon only") }, { value: "mtg+dcg", label: t("Beides", "Both") }]} />
    {games.includes("dcg") && <DigimonState open={open} />}
  </>;
}

export function SettingsDialog({ open, onClose, onSetup }: { open: boolean; onClose: () => void; onSetup: () => void }) {
  const { version, ask, toast, fail } = useApp();
  const newKey = async () => {
    if (!await ask(t("Alle bisher gekoppelten Handys und alte QR-Codes sind dann sofort ausgesperrt. Danach scannst du den neuen QR-Code unter „Scannen“.", "All phones paired so far and old QR codes are locked out at once. Afterwards scan the new QR code under “Scan”."), t("Neu koppeln", "Pair again"))) return;
    api("/api/pair/reset", { method: "POST" }).then(() => toast(t("Neuer QR-Code ist bereit", "The new QR code is ready"))).catch(fail);
  };
  const [sub, setSub] = useState<"backup" | "move" | "holder" | null>(null);
  return <>
    <Dialog open={open} onClose={onClose} label={t("Einstellungen", "Settings")}>
        <h2>{t("Einstellungen", "Settings")}</h2>
        <Choices open={open} />
        <CardData open={open} />
        <Online open={open} />
        <h3>{t("Hilfe und Daten", "Help and data")}</h3>
        <div className="set-row">
          <button className="btn" onClick={onSetup}><Icon name="scan" />{t("Einrichtungshilfe", "Setup help")}</button>
          <button className="btn" onClick={() => setSub("holder")}><Icon name="down" />{t("Halterung für dein Handy", "Holder for your phone")}</button>
          <button className="btn" onClick={newKey}><Icon name="scan" />{t("Handy neu koppeln", "Pair the phone again")}</button>
          <button className="btn" onClick={() => setSub("backup")}><Icon name="redo" />{t("Sicherung zurückholen", "Restore a backup")}</button>
          <button className="btn" onClick={() => setSub("move")}><Icon name="swap" />{t("Aus alter Version übernehmen", "Move from an old version")}</button>
        </div>
        <p className="small">
          Kartenscanner {version}. {t("Kartendaten von", "Card data from")} <a href="https://scryfall.com" target="_blank" rel="noreferrer">Scryfall</a> {t("und", "and")} <a href="https://digimoncard.io/api-documentation" target="_blank" rel="noreferrer">DigimonCard.io</a>,{" "}
          {t("Preise von", "prices from")} <a href="https://www.cardmarket.com" target="_blank" rel="noreferrer">Cardmarket</a>. {t("Digimon Card Game gehört Bandai.", "Digimon Card Game belongs to Bandai.")}
        </p>
        <p className="small" lang="en">
          Kartenscanner is unofficial Fan Content permitted under the Fan Content Policy. Not approved/endorsed by Wizards. Portions of the materials used are property of Wizards of the Coast. ©Wizards of the Coast LLC.
        </p>
        <p className="small">© 2026 Finraen, {t("Code unter MIT-Lizenz.", "code under the MIT License.")}</p>
        <div className="actions"><button className="btn" onClick={onClose}>{t("Fertig", "Done")}</button></div>
    </Dialog>
    <BackupDialog open={sub === "backup"} onClose={() => setSub(null)} />
    <Dialog open={sub === "move"} onClose={() => setSub(null)} label={t("Aus alter Version übernehmen", "Move from an old version")}>
      <h2>{t("Aus alter Version übernehmen", "Move from an old version")}</h2>
      <MoveIn />
      <div className="actions"><button className="btn ghost" onClick={() => setSub(null)}>{t("Zurück", "Back")}</button></div>
    </Dialog>
    <HolderDialog open={sub === "holder"} onClose={() => setSub(null)} />
  </>;
}

/** Was die App von selbst ins Internet schickt: nur Abrufe, nie deine Daten; abschaltbar. */
export function Online({ open }: { open: boolean }) {
  const { toast, fail } = useApp();
  const [on, setOn] = useState<boolean | null>(null);
  useEffect(() => { if (open) api<{ online: boolean }>("/api/settings").then(s => setOn(s.online)).catch(() => {}); }, [open]);
  if (on === null) return null;
  const set = (v: boolean) => api<{ online: boolean }>("/api/settings", { method: "POST", body: { online: v } }).then(s => { setOn(s.online); toast(t("Gespeichert", "Saved")); }).catch(fail);
  return <>
    <h3>{t("Internet", "Internet")}</h3>
    <p>{t("Beim Start Preise holen und nach einer neuen Version sehen? Kartenbilder lädt die App, wenn du eine Karte zum ersten Mal ansiehst. Deine Sammlung und deine Fotos bleiben immer auf diesem PC.", "Get prices and look for a new version at startup? Card images are loaded when you look at a card for the first time. Your collection and photos always stay on this PC.")}</p>
    <Tabs id="online" label={t("Beim Start online nachsehen", "Look online at startup")} value={on ? "on" : "off"} onChange={v => set(v === "on")} options={[{ value: "on", label: t("Ja", "Yes") }, { value: "off", label: t("Nein", "No") }]} />
  </>;
}

/** Neue Karten nachladen, ohne neue Programmversion. */
function CardData({ open }: { open: boolean }) {
  const { fail } = useApp();
  const [u, setU] = useState<UpdateState | null>(null);
  const load = () => api<UpdateState>("/api/update").then(setU).catch(() => {});
  const running = u?.state === "läuft";
  useEffect(() => { if (!open) return; load(); const timer = setInterval(load, running ? 1000 : 8000); return () => clearInterval(timer); }, [open, running]);
  if (!u) return null;
  const steps: Record<string, string> = { liste: t("Kartenliste laden", "Loading the card list"), texte: t("Kartentexte laden", "Loading card texts"), bilder: t(`Bilder ansehen, ${u.done} von ${u.total}`, `Looking at images, ${u.done} of ${u.total}`), speichern: t("Speichern", "Saving") };
  return (
    <div className="data-row">
      <div><b>{t("Kartendaten", "Card data")}</b><span role="status">{running ? `${steps[u.step] ?? ""} …`
        : u.state === "fehler" ? t("Hat nicht geklappt, es bleibt alles beim Alten. Ist der PC online?", "That did not work, nothing was changed. Is the PC online?")
        : u.state === "fertig" ? (u.new ? t(`Fertig, ${u.new} neue Drucke`, `Done, ${u.new} new printings`) : t("Alles aktuell", "Everything up to date"))
        : u.date ? `${t("Stand", "As of")} ${new Date(u.date).toLocaleDateString(locale)}` : t("Neue Sets gibt es hier ohne neue Programmversion", "Get new sets here without a new app version")}</span></div>
      <button className="btn" disabled={running} onClick={() => api<UpdateState>("/api/update", { method: "POST" }).then(setU).catch(fail)}><Icon name="redo" />{running ? t("Läuft", "Running") : t("Neue Karten laden", "Load new cards")}</button>
      {running && u.step === "bilder" && u.total > 0 && <progress aria-label={t("Fortschritt", "Progress")} value={u.done} max={u.total} />}
    </div>
  );
}

function BackupDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { fail, ask } = useApp();
  const { data } = useData<Copy[]>(open ? "/api/backups" : null, [open]);
  const restore = async (b: Copy) => {
    if (!await ask(t(`Der Stand vom ${when(b.time)} ersetzt deine jetzige Sammlung und deine Decks. Der jetzige Stand kommt vorher in die Sicherungen.`, `The state from ${when(b.time)} replaces your current collection and decks. The current state is saved as a backup first.`), t("Zurückholen", "Restore"))) return;
    try { await api("/api/backups/restore", { method: "POST", body: { file: b.file } }); location.reload(); } catch (e) { fail(e); }
  };
  return (
    <Dialog open={open} onClose={onClose} label={t("Sicherung zurückholen", "Restore a backup")}>
      <h2>{t("Sicherung zurückholen", "Restore a backup")}</h2>
      <p>{t("Die App sichert Sammlung und Decks bei jedem Start.", "The app backs up your collection and decks at every start.")}</p>
      <div className="pick">{data?.map(b => <button key={b.file} onClick={() => restore(b)}><span>{when(b.time)}</span><span className="tag">{b.decks} Decks</span><span className="n">{nCards(b.cards)}</span></button>)}
        {data && !data.length && <p>{t("Noch keine Sicherung vorhanden", "No backups yet")}</p>}</div>
      <div className="actions"><button className="btn ghost" onClick={onClose}>{t("Zurück", "Back")}</button></div>
    </Dialog>
  );
}

/** Umzug aus einem anderen Kartenscanner-Ordner; auch Teil der Einrichtungshilfe. */
export function MoveIn() {
  const { fail, ask } = useApp();
  const { data } = useData<Old[]>("/api/move");
  const [busy, setBusy] = useState(false);
  const take = async (path: string | null) => {
    if (!await ask(t("Sammlung und Decks aus dem alten Ordner ersetzen die Karten in dieser Version. Der jetzige Stand kommt vorher in die Sicherungen.", "The collection and decks from the old folder replace the cards in this version. The current state is saved as a backup first."), t("Übernehmen", "Take over"))) return;
    setBusy(true);
    try { const r = await api<{ ok: boolean }>("/api/move", { method: "POST", body: { path } }); if (r.ok) location.reload(); } catch (e) { fail(e); }
    setBusy(false);
  };
  return <>
    <p>{t("Übernimmt Sammlung, Decks und Einstellungen. Das Handy koppelst du danach einmal neu. Der alte Ordner bleibt, wie er ist.", "Takes over collection, decks and settings. Pair your phone once more afterwards. The old folder stays as it is.")}</p>
    <div className="pick">{data?.map(o => <button key={o.path} disabled={busy} onClick={() => take(o.path)}><span>{o.path}</span><span className="tag">{when(o.time)}</span><span className="n">{nCards(o.cards)}</span></button>)}</div>
    <button className="btn" style={{ alignSelf: "start" }} disabled={busy} onClick={() => take(null)}><Icon name="search" />{t("Ordner wählen", "Choose folder")}</button>
  </>;
}

/** Digimon-Liste kommt erst beim Einschalten von DigimonCard.io: Zustand anzeigen, solange das Fenster offen ist. */
function DigimonState({ open }: { open: boolean }) {
  const [state, setState] = useState("");
  useEffect(() => {
    if (!open) return;
    const poll = () => api<{ digimon: string }>("/api/settings").then(s => setState(s.digimon)).catch(() => {});
    poll(); const t = setInterval(poll, 1500); return () => clearInterval(t);
  }, [open]);
  const text: Record<string, string> = {
    "lädt": t("Digimon-Kartenliste wird von DigimonCard.io geladen …", "Loading the Digimon card list from DigimonCard.io …"),
    "bereit": t("Digimon-Kartenliste ist geladen.", "The Digimon card list is loaded."),
    "fehler": t("Die Digimon-Kartenliste konnte nicht geladen werden. Ist der PC online? Beim nächsten Start versucht es die App erneut.", "The Digimon card list could not be loaded. Is the PC online? The app tries again at the next start."),
  };
  return text[state] ? <p className="small" role="status">{text[state]}</p> : null;
}
