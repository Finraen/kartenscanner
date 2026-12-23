import { useEffect, useState } from "react";
import { api, colorLabel, eur, pixelPaint, type Card, type CollectionItem } from "../api";
import { store, useApp, useData } from "../state";
import { cardLang, locale, t } from "../i18n";
import { CardDetail } from "../components/CardDetail";
import { Cabinet, CardGrid, CountUp, Dialog, Failed, Icon, Loading, Pocket, Qty, Tabs } from "../components/ui";

type Lang = "all" | "DE" | "EN";

export function CollectionView() {
  const { game, toast } = useApp();
  const [q, setQ] = useState(""), [query, setQuery] = useState("");
  const [lang, setLang] = useState<Lang>((store.get("langFilter") as Lang) || "all");
  const [adding, setAdding] = useState(false);
  const [open, setOpen] = useState<string | null>(null); // Karte in der Großansicht
  useEffect(() => { const timer = setTimeout(() => setQuery(q), 180); return () => clearTimeout(timer); }, [q]);
  const { data, error, reload } = useData<{ items: CollectionItem[]; total: number; value: number; prices_date: string | null }>(`/api/collection?game=${game}&q=${encodeURIComponent(query)}`, [game]);
  if (error) return <Failed msg={error} />;
  if (!data) return <Loading />;

  const items = data.items.filter(i => lang === "all" || game === "dcg" || i.langs[lang]);
  const change = async (key: string, l: string, delta: number) => {
    try { await api("/api/collection", { method: "POST", body: { game, key, lang: l, delta } }); reload(); }
    catch (e) { toast((e as Error).message); }
  };
  // Farbverteilung fürs LCD: Balken je Kartenfarbe
  const byColor = new Map<string, { n: number; colors: string[] }>();
  for (const i of data.items) {
    const n = Object.values(i.langs).reduce((a, b) => a + b, 0), l = colorLabel(i.colors, game);
    const e = byColor.get(l) ?? { n: 0, colors: i.colors }; e.n += n; byColor.set(l, e);
  }
  const maxN = Math.max(1, ...[...byColor.values()].map(e => e.n));

  return (
    <div className="split">
      <Cabinet label={t("Sammlung", "Collection")} title={t("Sammlung", "Collection")} sub={data.prices_date ? `${t("Preise: Cardmarket, 30-Tage-Schnitt, Stand", "Prices: Cardmarket, 30-day average, as of")} ${new Date(data.prices_date).toLocaleDateString(locale)}` : `${game === "mtg" ? "Magic" : "Digimon"}, ${t("Deutsch und Englisch zusammen", "German and English combined")}`}
        screen={<>
          <div className="big"><CountUp value={data.total} /><small> {t("Karten", "cards")}</small></div>
          <div className="lbl">{data.items.length} {t("verschiedene, Wert", "different, value")} {eur(data.value)}</div>
          <div style={{ display: "grid", gap: 8, marginTop: 14 }}>
            {[...byColor].sort((a, b) => b[1].n - a[1].n).slice(0, 8).map(([label, e], i) => (
              <div key={label} style={{ display: "grid", gridTemplateColumns: "84px 1fr 40px", gap: 8, alignItems: "center", font: "400 19px/1 var(--pixel)", color: "var(--ink-2)" }}>
                <span>{label}</span>
                <span className="bar-fill" style={{ height: 10, borderRadius: 2, background: pixelPaint(e.colors).bg, width: `${(e.n / maxN) * 100}%`, boxShadow: `0 0 6px ${pixelPaint(e.colors).glow}`, animationDelay: `${150 + i * 70}ms` }} />
                <span style={{ textAlign: "right" }} className="num">{e.n}</span>
              </div>
            ))}
          </div>
        </>}
        controls={<button className="key" onClick={() => setAdding(true)}><Icon name="plus" />{t("Karte hinzufügen", "Add card")}</button>} />
      <section className="panel">
        <div className="bar">
          <label className="search grow" style={{ flex: "1 1 220px" }}><Icon name="search" /><input className="field" placeholder={t("Suchen", "Search")} value={q} onChange={e => setQ(e.target.value)} aria-label={t("In der Sammlung suchen", "Search the collection")} /></label>
          {game === "mtg" && <Tabs id="lang" value={lang} onChange={v => { setLang(v); store.set("langFilter", v); }}
            options={[{ value: "all", label: t("Alle", "All") }, { value: "DE", label: t("Deutsch", "German") }, { value: "EN", label: t("Englisch", "English") }]} />}
        </div>
        {items.length ? (
          <CardGrid items={items} render={i => {
            const n = Object.values(i.langs).reduce((a, b) => a + b, 0);
            const l = game === "dcg" ? "EN" : (i.langs.DE && !i.langs.EN ? "DE" : "EN");
            return (
              <div className="clickable" role="button" tabIndex={0} aria-label={t(`${i.name} groß anzeigen`, `Show ${i.name} large`)}
                onClick={() => setOpen(i.key)} onKeyDown={e => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), setOpen(i.key))}>
              <Pocket card={i} showPrice qty={<Qty need={n} />}>
                <div className="tools">
                  <button onClick={e => { e.stopPropagation(); change(i.key, l, -1); }} aria-label={`${i.name}: ${t("eine weniger", "one less")}`}>−</button>
                  <span>{Object.entries(i.langs).map(([k, v]) => `${v} ${k}`).join("  ")}</span>
                  <button onClick={e => { e.stopPropagation(); change(i.key, l, 1); }} aria-label={`${i.name}: ${t("eine mehr", "one more")}`}>+</button>
                </div>
              </Pocket>
              </div>
            );
          }} />
        ) : (
          <div className="empty-state"><div className="pocket placeholder" /><h2>{query ? t("Nichts gefunden", "Nothing found") : t("Deine Sammlung ist noch leer", "Your collection is still empty")}</h2>
            {query ? t("Versuch es mit dem englischen oder deutschen Namen", "Try the English or German name") : t("Scanne Karten mit dem Handy oder füge sie von Hand hinzu", "Scan cards with your phone or add them by hand")}</div>
        )}
      </section>
      <CardDetail game={game} cardKey={open} onClose={() => setOpen(null)} onChanged={reload} />
      <AddDialog open={adding} onClose={() => { setAdding(false); reload(); }} />
    </div>
  );
}

function AddDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { game, toast } = useApp();
  const [q, setQ] = useState(""), [lang, setLang] = useState<"DE" | "EN">(cardLang), [res, setRes] = useState<Card[]>([]);
  useEffect(() => {
    if (q.trim().length < 2) { setRes([]); return; }
    const timer = setTimeout(() => api<Card[]>(`/api/search?game=${game}&q=${encodeURIComponent(q)}`).then(setRes).catch(() => setRes([])), 200);
    return () => clearTimeout(timer);
  }, [q, game]);
  return (
    <Dialog open={open} onClose={onClose} label={t("Karte hinzufügen", "Add card")}>
      <h2>{t("Karte hinzufügen", "Add card")}</h2>
      <div className="bar">
        <label className="search" style={{ flex: "1 1 auto" }}><Icon name="search" /><input className="field" placeholder={t("Name oder Nummer", "Name or number")} value={q} onChange={e => setQ(e.target.value)} autoFocus aria-label={t("Karte suchen", "Search for a card")} /></label>
        {game === "mtg" && <Tabs id="add-lang" value={lang} onChange={setLang} options={[{ value: "DE", label: t("Deutsch", "German") }, { value: "EN", label: t("Englisch", "English") }]} />}
      </div>
      <div className="results">
        {res.map(c => (
          <button key={c.key} onClick={async () => {
            await api("/api/collection", { method: "POST", body: { game, key: c.key, lang: game === "dcg" ? "EN" : lang, delta: 1 } });
            toast(`${lang === "DE" && c.de ? c.de : c.name} ${t("hinzugefügt", "added")}`);
          }}>
            <Pocket card={c} /><div className="cap">{lang === "DE" && c.de ? c.de : c.name}</div>
          </button>
        ))}
      </div>
      <div className="actions"><button className="btn" onClick={onClose}>{t("Fertig", "Done")}</button></div>
    </Dialog>
  );
}
