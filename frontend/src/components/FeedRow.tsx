import { Lang } from "../i18n";
import { colorForSlot } from "../playerColors";
import GameIcon from "./GameIcon";
import { FeedItem } from "../liveFeedStore";

export default function FeedRow({ item, lang, t }: { item: FeedItem; lang: Lang; t: (k: string, v?: Record<string, string | number>) => string }) {
  const when = formatWhen(item.ts, lang);
  if (item.kind === "check") {
    return (
      <li className="flex flex-wrap items-center gap-2 px-4 py-3 text-body-sm">
        <GameIcon game={item.finderGame} size={18} />
        <span className={`font-medium ${colorForSlot(item.finder)}`}>{item.finder}</span>
        <span className="text-steel">{t("live.row.found")}</span>
        <span className="text-ink font-medium">{item.item}</span>
        <LocationChip name={item.location} />
        {item.recv !== item.finder && (
          <>
            <span className="text-steel">{t("live.row.for")}</span>
            <GameIcon game={item.recvGame} size={18} />
            <span className={`font-medium ${colorForSlot(item.recv)}`}>{item.recv}</span>
          </>
        )}
        <span className="ml-auto shrink-0 text-caption text-steel tabular-nums">{when}</span>
      </li>
    );
  }
  if (item.kind === "hint") {
    return (
      <li className="flex flex-wrap items-center gap-2 px-4 py-3 text-body-sm">
        <span className="inline-flex h-5 items-center rounded-pill bg-card-gray px-2 text-caption-up uppercase text-steel">
          {t("live.row.hint_tag")}
        </span>
        <span className="text-ink font-medium">{item.item}</span>
        <span className="text-steel">{t("live.row.hint_for")}</span>
        <span className={`font-medium ${colorForSlot(item.recv)}`}>{item.recv}</span>
        <span className="text-steel">{t("live.row.in")}</span>
        <span className={`font-medium ${colorForSlot(item.finder)}`}>{item.finder}</span>
        <LocationChip name={item.location} />
        <span className="ml-auto shrink-0 text-caption text-steel tabular-nums">{when}</span>
      </li>
    );
  }
  if (item.kind === "death") {
    return (
      <li className="flex flex-wrap items-center gap-2 px-4 py-3 text-body-sm">
        <span className="inline-flex h-5 items-center rounded-pill bg-card-peach px-2 text-caption-up uppercase text-semantic-error">
          {t("live.row.death_tag")}
        </span>
        {item.game && <GameIcon game={item.game} size={18} />}
        <span className={`font-medium ${colorForSlot(item.name)}`}>{item.name}</span>
        <span className="text-steel">{t("live.row.died")}</span>
        {item.cause && <LocationChip name={item.cause} />}
        <span className="ml-auto shrink-0 text-caption text-steel tabular-nums">{when}</span>
      </li>
    );
  }
  return (
    <li className="flex flex-wrap items-center gap-2 px-4 py-3 text-body-sm">
      <span className="inline-flex h-5 items-center rounded-pill bg-card-mint px-2 text-caption-up uppercase text-brand-green">
        {t("live.row.goal_tag")}
      </span>
      {item.game && <GameIcon game={item.game} size={18} />}
      <span className={`font-medium ${colorForSlot(item.name)}`}>{item.name}</span>
      <span className="text-steel">{t("live.row.goaled")}</span>
      <span className="ml-auto shrink-0 text-caption text-steel tabular-nums">{when}</span>
    </li>
  );
}

function LocationChip({ name }: { name: string }) {
  return (
    <span className="inline-flex max-w-full items-center truncate rounded-md bg-surface px-2 py-0.5 font-mono text-caption text-slate">
      {name}
    </span>
  );
}

const DAY_MS = 24 * 60 * 60 * 1000;

function formatWhen(epochSeconds: number, lang: string): string {
  const locale = lang === "fr" ? "fr-FR" : "en-US";
  const date = new Date(epochSeconds * 1000);
  if (Date.now() - date.getTime() > DAY_MS) {
    // Older than a day: show the date, drop the seconds.
    return date.toLocaleString(locale, {
      day: "numeric",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
    });
  }
  return date.toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}
