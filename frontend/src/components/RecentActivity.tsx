import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useT } from "../i18n";
import { FeedItem, subscribeFeed } from "../liveFeedStore";
import FeedRow from "./FeedRow";

const RECENT_COUNT = 5;

// Reads the shared live-feed buffer populated by LiveFeedCollector, so the
// dashboard gets the same history + live updates as the Live Feed page.
export default function RecentActivity() {
  const { t, lang } = useT();
  const [items, setItems] = useState<FeedItem[]>([]);

  useEffect(() => subscribeFeed(setItems), []);

  return (
    <section className="mx-auto max-w-[1200px] px-4 sm:px-6 pt-10 sm:pt-section-sm pb-10 sm:pb-section-sm">
      <div className="mb-6 sm:mb-8 flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="text-caption-up uppercase text-primary">{t("dash.recent.kicker")}</div>
          <h2 className="mt-2 text-display-sm sm:text-display-md text-ink">{t("dash.recent.title")}</h2>
        </div>
        <Link to="/live" className="text-body-sm text-steel hover:text-ink">
          {t("dash.recent.view_all")} →
        </Link>
      </div>
      <ul className="rounded-lg border hair bg-canvas divide-y hair-soft transition-colors duration-300">
        {items.slice(0, RECENT_COUNT).map((it) => (
          <FeedRow key={it.id} item={it} lang={lang} t={t} />
        ))}
        {items.length === 0 && (
          <li className="px-4 py-8 text-center text-body-sm text-stone">{t("live.empty")}</li>
        )}
      </ul>
    </section>
  );
}
