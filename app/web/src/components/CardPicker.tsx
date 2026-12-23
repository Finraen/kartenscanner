import { useEffect, useState, type ReactNode } from "react";
import { api, type Card, type Game } from "../api";
import { cardLang, t } from "../i18n";
import { Dialog, Icon, Pocket, Tabs } from "./ui";

/** Suchfeld mit Treffern. Zustand immer sichtbar: suchen, nichts gefunden, Fehler. */
export function CardSearch({ game, placeholder, focus, german, onPick, children }: { game: Game; placeholder: string; focus?: boolean; german?: boolean; onPick: (c: Card) => void; children?: ReactNode }) {
  const [q, setQ] = useState(""), [res, setRes] = useState<Card[]>([]), [state, setState] = useState<"" | "busy" | "done" | "error">("");
  const word = q.trim();
  useEffect(() => {
    if (word.length < 2) { setRes([]); setState(""); return; }
    let live = true;
    setState("busy");
    const timer = setTimeout(() => api<Card[]>(`/api/search?game=${game}&q=${encodeURIComponent(word)}`)
      .then(r => { if (live) { setRes(r); setState("done"); } }).catch(() => { if (live) { setRes([]); setState("error"); } }), 200);
    return () => { live = false; clearTimeout(timer); };
  }, [word, game]);
  return <>
    <div className="bar">
      <label className="search wide"><Icon name="search" /><input className="field" placeholder={placeholder} value={q} onChange={e => setQ(e.target.value)} data-autofocus={focus || undefined} aria-label={t("Karte suchen", "Search for a card")} /></label>
      {children}
    </div>
    <p className="small-note" role="status">{state === "busy" ? t("Sucht …", "Searching …") : state === "error" ? t("Die Suche hat nicht geklappt. Tippe den Namen noch einmal.", "The search failed. Type the name again.")
      : state === "done" ? (res.length ? t(`${res.length} Treffer`, `${res.length} ${res.length === 1 ? "result" : "results"}`) : t(`Keine Karte mit „${word}“ gefunden`, `No card found for “${word}”`)) : t("Mindestens 2 Buchstaben eingeben", "Type at least 2 letters")}</p>
    {res.length > 0 && <div className="results">
      {res.map(c => <button key={c.key} onClick={() => onPick(c)}><Pocket card={c} /><div className="cap">{german && c.de ? c.de : c.name}</div></button>)}
    </div>}
  </>;
}

/** Karte suchen und auswählen; bleibt offen, damit man mehrere hintereinander nehmen kann. */
export function CardPicker({ open, onClose, title, game, askLang, onPick }: { open: boolean; onClose: () => void; title: string; game: Game; askLang?: boolean; onPick: (c: Card, lang: "DE" | "EN") => void }) {
  const [lang, setLang] = useState<"DE" | "EN">(cardLang);
  return (
    <Dialog open={open} onClose={onClose} label={title}>
      <h2>{title}</h2>
      <CardSearch game={game} focus german={lang === "DE"} placeholder={t("Name oder Nummer", "Name or number")} onPick={c => onPick(c, game === "dcg" ? "EN" : lang)}>
        {askLang && game === "mtg" && <Tabs id="add-lang" label={t("Sprache der Karte", "Card language")} value={lang} onChange={setLang} options={[{ value: "DE", label: t("Deutsch", "German") }, { value: "EN", label: t("Englisch", "English") }]} />}
      </CardSearch>
      <div className="actions"><button className="btn" onClick={onClose}>{t("Fertig", "Done")}</button></div>
    </Dialog>
  );
}
