"use client";

import { useId, type CSSProperties, type ReactNode } from "react";
import { ArrowUpRight } from "lucide-react";

import "./faq-drawer.css";

export type FaqCard = {
  id: string;
  tab: string;
  q: string;
  a: string;
};

export type FaqDrawerOptions = {
  label?: string;
  title?: string;
  lead?: string;
  drawer?: string;
  count?: number;
  open?: "none" | "1" | "2" | "3" | "4" | "5" | "6" | "7";
  single?: boolean;
  askNote?: string;
  askLabel?: string;
  askHref?: string;
  finish?: "auto" | "aluminium" | "graphite";
};

export type FaqDrawerProps = FaqDrawerOptions & {
  cards: readonly FaqCard[];
  id?: string;
  className?: string;
  style?: CSSProperties;
  headArt?: ReactNode;
};

const tabStations = [4, 36, 68];

function safeHref(value: string) {
  const href = value.trim();
  return /^(https?:\/\/|mailto:|tel:|\/(?!\/)|#|\.\.?\/)/i.test(href) ? href : "#";
}

/** A recessed filing tray with native, keyboard-operable card disclosures. */
export function FaqDrawer({
  cards,
  id,
  className,
  style,
  headArt,
  label = "Questions",
  title = "Frequently asked questions",
  lead,
  drawer = "FAQ index",
  count = 7,
  open = "none",
  single = true,
  askNote,
  askLabel,
  askHref = "#",
  finish = "auto",
}: FaqDrawerProps) {
  const group = useId();
  const visibleCards = cards.slice(0, Math.min(7, Math.max(3, Math.round(count) || 7)));

  return (
    <section id={id} className={`fq${className ? ` ${className}` : ""}`} style={style}
      data-finish={finish} aria-labelledby={`${group}-title`}>
      <div className="fq-wrap">
        <header className="fq-head">
          <p className="fq-label">{label}</p>
          <h2 className="fq-title" id={`${group}-title`}>{title}</h2>
          {lead && <p className="fq-lead">{lead}</p>}
          {headArt}
        </header>
        <div className="fq-cabinet">
          <div className="fq-drawer">
            <div className="fq-tray">
              {visibleCards.map((card, index) => {
                const number = `Q.${String(index + 1).padStart(2, "0")}`;
                const depth = (visibleCards.length - 1 - index) / Math.max(1, visibleCards.length - 1);
                return (
                  <details
                    key={card.id}
                    className="fq-card"
                    name={single ? group : undefined}
                    open={open === String(index + 1)}
                    style={{ "--fq-depth": depth, "--fq-tab-at": `${tabStations[index % tabStations.length]}%` } as CSSProperties}
                  >
                    <summary className="fq-edge">
                      <span className="fq-tab" aria-hidden="true">{card.tab}</span>
                      <span className="fq-no" aria-hidden="true">{number}</span>
                      <span>{card.q}</span>
                      <span className="fq-mark" aria-hidden="true" />
                    </summary>
                    <div className="fq-face">
                      <p>{card.a}</p>
                      <p className="fq-filed" aria-hidden="true">{card.tab} / {number}</p>
                    </div>
                  </details>
                );
              })}
            </div>
            <div className="fq-front" aria-hidden="true">
              <span className="fq-holder"><span>{drawer}</span></span>
              <span className="fq-pull" />
            </div>
          </div>
          {(askNote || askLabel) && (
            <div className="fq-ask">
              {askNote && <p>{askNote}</p>}
              {askLabel && <a className="fq-key" href={safeHref(askHref)}>{askLabel} <ArrowUpRight size={15} aria-hidden="true" /></a>}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

export default FaqDrawer;
