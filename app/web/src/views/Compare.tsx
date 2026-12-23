import { useEffect, useState } from "react";
import { CardDetail } from "../components/CardDetail";
import { eur, shown, type CompareResult } from "../api";
import { useApp, useData } from "../state";
import { nCards, t } from "../i18n";
import { Cabinet, CardGrid, CopyKey, CountUp, copyText, deckTint, Drawer, Failed, Icon, Lines, Loading, Openable, PixelMap, Pocket, Qty, useNotice } from "../components/ui";

export function CompareView({ target, base }: { target: string; base: string }) {
  const { game, setGame, toast, fail } = useApp();
  const [open, setOpen] = useState<string | null>(null);
  const { data: r, error, reload } = useData<CompareResult>(`/api/compare/${target}/${base}`);
  const [drawer, setDrawer] = useState<{ copied: boolean } | null>(null);
  const [notice, flash] = useNotice();
  useEffect(() => { if (r && r.game !== game) setGame(r.game); }, [r, game, setGame]);
  if (error) return <Failed msg={error} back />;
  if (!r) return <Loading />;

  const addN = r.add.reduce((s, c) => s + c.need, 0), remN = r.remove.reduce((s, c) => s + c.need, 0);
  // Pixelkarte des Zieldecks: bleibt = an, rein aus der Sammlung = an, zu kaufen = aus
  const cells = [
    ...Array.from({ length: r.keep }, () => ({ colors: [] as string[], paint: "var(--ink-3)", on: true, title: t("bleibt", "stays") })),
    ...r.add.flatMap(c => Array.from({ length: c.need }, (_, i) => ({ colors: c.colors, on: i < c.have, title: c.name }))),
  ];
  return (
    <div className="split">
      <Cabinet label={t("Umbau", "Rebuild")} title={r.target.name} sub={`${t("Umbau aus", "Rebuilt from")} ${r.base.name}`} tint={deckTint(r.add)} notice={notice}
        head={<a className="knob" href={`#/deck/${target}`} aria-label={t("Zurück zum Deck", "Back to the deck")}><Icon name="back" /></a>}
        screen={<>
          <div className="big"><CountUp value={r.buy_total} /><small> {t("zu kaufen", "to buy")}</small></div>
          <div className="lbl">{t("Für den Umbau", "For the rebuild")}</div>
          <PixelMap cells={cells} />
          <div className="screen-row"><span>+{addN} {t("rein", "in")}</span><span>−{remN} {t("raus", "out")}</span><span>{r.keep} {t("bleiben", "stay")}</span></div>
          {r.buy_total > 0 && <div className="screen-row"><span>{t("Kaufen für", "Buy for")}</span><b>{eur(r.buy_cost)}</b></div>}
        </>}
        controls={<CopyKey label={r.buy_total ? t(`${r.buy_total} fehlende kopieren`, `Copy ${r.buy_total} missing`) : t("Alles vorhanden", "Nothing to buy")} disabled={!r.buy_total}
          onCopy={async () => { const ok = await copyText(r.text); if (ok) flash(t("kopiert!", "copied!")); setDrawer({ copied: ok }); return ok; }} />} />

      <section className="panel">
        {r.add.length || r.remove.length ? (
          <div className="swap">
            <div className="col in">
              <div className="bar"><h2>{t("Rein", "In")}</h2><span className="n">{nCards(addN)}, {t("aus der Sammlung oder kaufen", "from your collection or to buy")}</span></div>
              <CardGrid items={r.add} render={c => <Openable label={`${c.need}× ${shown(c)}, ${Math.min(c.have, c.need)} ${t("vorhanden", "owned")}${c.price ? `, ${eur(c.price)}` : ""}`} onOpen={() => setOpen(c.key)}><Pocket card={c} showPrice missing={c.have === 0 ? c.need : 0} qty={<Qty have={c.have} need={c.need} />} />{c.have < c.need && <div className="cap2">{shown(c)}</div>}</Openable>} />
            </div>
            <div className="col out">
              <div className="bar"><h2>{t("Raus", "Out")}</h2><span className="n">{nCards(remN)}, {t("zurück in die Sammlung", "back to your collection")}</span></div>
              <CardGrid items={r.remove} render={c => <Openable label={`${c.need}× ${shown(c)}`} onOpen={() => setOpen(c.key)}><Pocket card={c} qty={<Qty need={c.need} minus />} /></Openable>} />
            </div>
          </div>
        ) : <div className="empty-state"><h2>{t("Die Decks sind gleich", "The decks are identical")}</h2></div>}
      </section>
      <Drawer open={!!drawer} onClose={() => setDrawer(null)} title={t("Für Cardmarket", "For Cardmarket")}>
        <p>{drawer?.copied ? t("In der Zwischenablage. ", "Copied to the clipboard. ") : ""}{nCards(r.buy_total)} {t("zum Kaufen, zusammen etwa", "to buy, about")} {eur(r.buy_cost)}{t(". Bei Cardmarket in deine Wants-Liste einfügen.", " in total. Paste the list into your wants list on Cardmarket.")}</p>
        <Lines>{r.text}</Lines>
        <button className="btn primary" onClick={async () => { if (await copyText(r.text)) toast(t("Kopiert", "Copied")); else fail(new Error(t("Kopieren hat nicht geklappt. Markiere die Liste und drücke Strg+C.", "Copying did not work. Select the list and press Ctrl+C."))); }}><Icon name="copy" />{t("Nochmal kopieren", "Copy again")}</button>
      </Drawer>
      <CardDetail game={r.game} cardKey={open} onClose={() => setOpen(null)} onChanged={reload} />
    </div>
  );
}
