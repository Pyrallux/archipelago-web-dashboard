import { useEffect, useState } from "react";
import { useT } from "../i18n";
import FeedRow from "../components/FeedRow";
import LoadingScreen, { markConnected } from "../components/LoadingScreen";
import { FeedItem, isFeedReady, subscribeFeed } from "../liveFeedStore";

type Kind = FeedItem["kind"];
const KINDS: Kind[] = ["check", "hint", "goal", "death"];
const KIND_LABEL: Record<Kind, string> = {
  check: "live.tab.checks",
  hint: "live.tab.hints",
  goal: "live.tab.goals",
  death: "live.tab.deaths",
};

export default function LiveFeed() {
  const { t, lang } = useT();
  const [items, setItems] = useState<FeedItem[]>([]);
  const [selected, setSelected] = useState<Set<Kind>>(new Set(KINDS));
  const [ready, setReady] = useState(isFeedReady());

  // The socket subscription itself lives in LiveFeedCollector; this just reads its buffer.
  useEffect(() => subscribeFeed((its) => {
    setItems(its);
    setReady(isFeedReady());
  }), []);

  useEffect(() => {
    if (ready) markConnected();
  }, [ready]);

  if (!ready) return <LoadingScreen />;

  const allSelected = selected.size === KINDS.length;
  const visible = allSelected ? items : items.filter((i) => selected.has(i.kind));
  const toggle = (k: Kind) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(k)) next.delete(k);
      else next.add(k);
      return next;
    });

  return (
    <div className="mx-auto max-w-[1200px] px-4 sm:px-6 py-12">
      <header className="border-b hair pb-8">
        <div className="text-caption-up uppercase text-primary">{t("live.kicker")}</div>
        <h1 className="mt-2 text-display-sm sm:text-display-md text-ink">{t("live.title")}</h1>
        <p className="mt-2 text-body-sm text-slate">{t("live.intro")}</p>
      </header>

      <div className="mt-8 flex flex-wrap gap-3" role="group" aria-label={t("live.title")}>
        <PillTab active={allSelected} onClick={() => setSelected(new Set(KINDS))}>{t("live.tab.all")}</PillTab>
        {KINDS.map((k) => (
          <PillToggle key={k} checked={selected.has(k)} onChange={() => toggle(k)}>{t(KIND_LABEL[k])}</PillToggle>
        ))}
      </div>

      <div className="mt-6 rounded-lg border hair bg-canvas transition-colors duration-300">
        <ul className="divide-y hair-soft">
          {visible.map((it) => (
            <FeedRow key={it.id} item={it} lang={lang} t={t} />
          ))}
          {visible.length === 0 && (
            <li className="px-4 py-12 text-center text-body-sm text-stone">{t("live.empty")}</li>
          )}
        </ul>
      </div>
    </div>
  );
}

function PillTab({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      className={`h-10 rounded-pill border px-5 text-body-sm font-medium transition-colors ${
        active ? "bg-primary text-white border-primary" : "border-hairline text-ink hover:bg-surface"
      }`}
    >
      {children}
    </button>
  );
}

function PillToggle({ checked, onChange, children }: { checked: boolean; onChange: () => void; children: React.ReactNode }) {
  return (
    <label
      className={`inline-flex h-10 cursor-pointer select-none items-center rounded-pill border px-5 text-body-sm font-medium transition-colors focus-within:ring-2 focus-within:ring-primary ${
        checked ? "bg-primary text-white border-primary" : "border-hairline text-ink hover:bg-surface"
      }`}
    >
      <input type="checkbox" className="sr-only" checked={checked} onChange={onChange} />
      {children}
    </label>
  );
}
