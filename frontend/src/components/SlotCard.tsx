import { Link } from "react-router-dom";
import { Slot } from "../api";
import ProgressBar from "./ProgressBar";
import BadgePill from "./BadgePill";
import GameIcon from "./GameIcon";
import MarqueeText from "./MarqueeText";
import { useT } from "../i18n";
import { tagLabel, useConfig } from "../config";

const TINTS = [
  "bg-card-peach",
  "bg-card-rose",
  "bg-card-mint",
  "bg-card-lavender",
  "bg-card-sky",
  "bg-card-yellow",
  "bg-card-cream",
];

export default function SlotCard({ slot, compact = false }: { slot: Slot; compact?: boolean }) {
  const { t, lang } = useT();
  const config = useConfig();
  const blockedTag = config.hints.blocked_tag;
  const blockedDef = config.hints.tags.find((tg) => tg.id === blockedTag);
  const blockedText = blockedDef
    ? `${blockedDef.emoji ? blockedDef.emoji + " " : ""}${tagLabel(blockedDef, lang)}`
    : blockedTag;
  const tint = TINTS[slot.slot % TINTS.length];
  return (
    <Link
      to={`/slot/${encodeURIComponent(slot.name)}`}
      className={`group block rounded-lg border hair bg-canvas ${compact ? "p-5" : "p-6"} transition-colors duration-300 hover:shadow-card`}
    >
      <div className={`${compact ? "mb-3" : "mb-4"} inline-flex max-w-full items-center gap-2 rounded-md ${tint} px-2.5 py-1`}>
        <span
          className={`h-1.5 w-1.5 shrink-0 rounded-pill ${slot.online ? "bg-semantic-success" : "bg-stone"}`}
          aria-label={slot.online ? t("slot.online") : t("slot.offline")}
        />
        <span className="shrink-0"><GameIcon game={slot.game} size={16} /></span>
        <MarqueeText className="font-mono text-caption text-tintInk">{slot.game}</MarqueeText>
      </div>
      <div className="flex items-center gap-2">
        <span className="text-title-sm text-ink truncate">{slot.name}</span>
        {slot.blocked && blockedTag && (
          <span className="shrink-0" title={t("slot.blocked_title")}>
            <BadgePill tone="orange">{blockedText}</BadgePill>
          </span>
        )}
        {slot.goal_completed && (
          <span className="ml-auto shrink-0"><BadgePill tone="success">{t("slot.goal")}</BadgePill></span>
        )}
      </div>

      <div className={`${compact ? "mt-3" : "mt-5"} flex items-baseline gap-2`}>
        <span className={`${compact ? "text-display-sm" : "text-display-md"} text-ink tabular-nums`}>{slot.percent.toFixed(0)}</span>
        <span className="text-body-sm text-stone">%</span>
        <span className="ml-auto text-body-sm text-slate tabular-nums">
          {slot.checked}<span className="text-stone"> / {slot.total}</span>
        </span>
      </div>
      <div className="mt-2"><ProgressBar value={slot.checked} total={slot.total} /></div>

      <div className={`${compact ? "mt-3" : "mt-4"} flex items-center justify-between text-caption text-slate`}>
        <span><span className="text-stone">{t("slot.remaining")} </span>{slot.remaining}</span>
        <span><span className="text-stone">{t("slot.accessible")} </span>{slot.accessible ?? "–"}</span>
        <span><span className="text-stone">{t("slot.hints")} </span>{slot.open_hints}</span>
      </div>
    </Link>
  );
}
