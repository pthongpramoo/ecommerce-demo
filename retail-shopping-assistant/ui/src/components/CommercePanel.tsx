// SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
// SPDX-License-Identifier: Apache-2.0

/**
 * Partner-shop activity panel for the multi-shop demo.
 *
 * Renders the platform commerce connector's event stream for the current
 * conversation: which shops were searched, how their offers compared, the
 * selected shop's cart, the approval wait, and the order result -- plus the
 * raw ACP calls underneath, so the audience can see the protocol at work.
 * Read-only: every action still goes through the conversation.
 */

import React, { useEffect, useMemo, useState } from "react";

import "../commerce.css";

const COMMERCE_BASE = import.meta.env.VITE_COMMERCE_BASE_URL || "/api/commerce";

interface OfferBrief {
  offer_ref: string;
  shop_name: string;
  name: string;
  price: string;
  delivery: string;
  delivery_th?: string;
  warranty: string;
  warranty_th?: string;
  image_url?: string | null;
  reasons?: string[];
  reasons_th?: string[];
}

interface CheckoutView {
  checkout_ref: string;
  status: string;
  approval: string;
  shop_name?: string;
  acp_session_id?: string;
  acp_status?: string;
  line_items?: { name: string; quantity: number; total: string; base?: string }[];
  total?: string;
  coupon?: { code: string; name?: string; amount: string } | null;
  coupon_attempts?: { code: string; applied: boolean; reason_th?: string }[];
  delivery?: { title?: string; carrier?: string; arrives?: string } | null;
  warranty?: string | null;
  warranty_th?: string | null;
  arrives_th?: string | null;
  order?: { id: string } | null;
}

interface CommerceEvent {
  id: string;
  ts: number;
  kind: "stage" | "protocol" | "gate";
  stage?: string;
  label?: string;
  label_th?: string;
  target_name?: string;
  method?: string;
  path?: string;
  status?: number;
  ms?: number;
  error?: string;
  matches?: OfferBrief[];
  excluded?: OfferBrief[];
  checkout?: CheckoutView;
}

const STEPS: { key: string; stages: string[] }[] = [
  { key: "search", stages: ["searching_shops"] },
  { key: "compare", stages: ["comparing_offers"] },
  { key: "cart", stages: ["preparing_cart"] },
  { key: "approve", stages: ["awaiting_approval"] },
  { key: "checkout", stages: ["checking_out", "order_confirmed", "checkout_declined"] },
];

// Panel copy (the panel only appears in the Thai booth). Shop, brand and
// product names, prices, order IDs and protocol lines stay as the shops and
// ACP write them.
const t = {
  eyebrow: "ตัวเชื่อมต่อการค้าของแพลตฟอร์ม",
  title: "ร้านค้าพันธมิตร",
  live: "เชื่อมต่อแล้ว",
  idle: "รอเชื่อมต่อ",
  mock: "ร้านค้าจำลองสำหรับเดโม",
  steps: {
    search: "ค้นหาร้านค้า",
    compare: "เปรียบเทียบข้อเสนอ",
    cart: "เตรียมตะกร้า",
    approve: "รอผู้ซื้อยืนยัน",
    checkout: "ชำระเงิน",
  } as Record<string, string>,
  declined: "ยกเลิกแล้ว",
  empty:
    "ลองถามหาสินค้า พร้อมงบประมาณ วันที่ต้องการรับของ หรือการรับประกัน แล้วดูผู้ช่วยเปรียบเทียบข้อเสนอจากร้านค้าพันธมิตรที่นี่",
  comparison: "เปรียบเทียบข้อเสนอ",
  arrives: "ส่งถึง",
  ruledOut: (n: number) => `${n} ข้อเสนอที่ไม่ผ่านเงื่อนไข`,
  cart: (shop: string) => `ตะกร้าที่ ${shop}`,
  confirmed: (id: string) => `คำสั่งซื้อ ${id} ยืนยันแล้ว (เดโม)`,
  cancelled: "ยกเลิกแล้ว: ไม่มีคำสั่งซื้อ",
  awaiting: "รอผู้ซื้อยืนยัน",
  total: "ยอดรวม",
  coupon: (code: string) => `คูปอง ${code}`,
  couponRejected: (code: string, why: string) => `คูปอง ${code}: ${why}`,
  protocol: "การเรียกโปรโตคอล",
};

const formatTime = (ts: number) =>
  new Date(ts * 1000).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });

const CommercePanel: React.FC<{ conversationId: string }> = ({ conversationId }) => {
  const [events, setEvents] = useState<CommerceEvent[]>([]);
  const [connected, setConnected] = useState(false);
  const [shops, setShops] = useState<{ shop_id: string; name: string; protocol: string }[]>([]);

  useEffect(() => {
    let cancelled = false;
    fetch(`${COMMERCE_BASE}/shops`)
      .then((response) => (response.ok ? response.json() : { shops: [] }))
      .then((body) => {
        if (!cancelled) setShops(Array.isArray(body?.shops) ? body.shops : []);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    setEvents([]);
    if (!conversationId || typeof EventSource === "undefined") return undefined;
    const source = new EventSource(
      `${COMMERCE_BASE}/events?conversation_id=${encodeURIComponent(conversationId)}`
    );
    source.onopen = () => setConnected(true);
    source.onerror = () => setConnected(false);
    source.onmessage = (message) => {
      try {
        const event = JSON.parse(message.data) as CommerceEvent;
        setEvents((current) =>
          current.some((e) => e.id === event.id) ? current : [...current, event]
        );
      } catch {
        // Ignore malformed frames; the panel is informational.
      }
    };
    return () => source.close();
  }, [conversationId]);

  const view = useMemo(() => {
    const stages = events.filter((e) => e.kind === "stage");
    const lastStage = stages[stages.length - 1]?.stage;
    const comparison = [...stages].reverse().find((e) => e.stage === "comparing_offers");
    const checkout = [...stages].reverse().find((e) => e.checkout)?.checkout;
    const activeStep = STEPS.findIndex((step) => step.stages.includes(lastStage || ""));
    return { lastStage, comparison, checkout, activeStep };
  }, [events]);

  const log = events.filter((e) => e.kind !== "stage" || e.stage === "searching_shops");

  return (
    <aside className="commerce-panel" aria-label="Partner shop activity">
      <header className="commerce-panel__header">
        <div>
          <p className="commerce-panel__eyebrow">{t.eyebrow}</p>
          <h2>{t.title}</h2>
        </div>
        <span className={`commerce-panel__live ${connected ? "is-live" : ""}`}>
          {connected ? t.live : t.idle}
        </span>
      </header>

      <div className="commerce-panel__shops">
        {shops.map((shop) => (
          <span key={shop.shop_id} className="commerce-chip">
            {shop.name} · {shop.protocol.toUpperCase()}
          </span>
        ))}
        <span className="commerce-chip commerce-chip--muted">{t.mock}</span>
      </div>

      <ol className="commerce-steps">
        {STEPS.map((step, index) => {
          const declined = step.key === "checkout" && view.lastStage === "checkout_declined";
          const state =
            view.activeStep < 0 || index > view.activeStep
              ? "todo"
              : index === view.activeStep &&
                  !["order_confirmed", "checkout_declined"].includes(view.lastStage || "")
                ? "active"
                : "done";
          return (
            <li key={step.key} className={`commerce-step commerce-step--${declined ? "declined" : state}`}>
              <span className="commerce-step__dot" />
              {declined ? t.declined : t.steps[step.key]}
            </li>
          );
        })}
      </ol>

      <div className="commerce-panel__body">
        {!events.length && (
          <p className="commerce-empty">{t.empty}</p>
        )}

        {view.comparison && (
          <section className="commerce-section">
            <h3>{t.comparison}</h3>
            {(view.comparison.matches || []).map((offer) => (
              <article key={offer.offer_ref} className="commerce-offer">
                {offer.image_url && <img src={offer.image_url} alt="" />}
                <div>
                  <p className="commerce-offer__shop">{offer.shop_name}</p>
                  <p className="commerce-offer__name">{offer.name}</p>
                  <p className="commerce-offer__meta">
                    <strong>{offer.price}</strong> · {t.arrives}{" "}
                    {offer.delivery_th || offer.delivery.split(" ")[0]} ·{" "}
                    {offer.warranty_th || offer.warranty}
                  </p>
                </div>
              </article>
            ))}
            {!!view.comparison.excluded?.length && (
              <details className="commerce-excluded">
                <summary>{t.ruledOut(view.comparison.excluded.length)}</summary>
                <ul>
                  {view.comparison.excluded.map((offer) => (
                    <li key={offer.offer_ref}>
                      <span>
                        {offer.shop_name}: {offer.name}
                      </span>
                      <em>{(offer.reasons_th || offer.reasons || []).join("; ")}</em>
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </section>
        )}

        {view.checkout && (
          <section className="commerce-section">
            <h3>{t.cart(view.checkout.shop_name ?? "")}</h3>
            <div className={`commerce-cart commerce-cart--${view.checkout.status}`}>
              <span className="commerce-cart__badge">
                {view.checkout.status === "completed"
                  ? t.confirmed(view.checkout.order?.id ?? "")
                  : view.checkout.status === "canceled"
                    ? t.cancelled
                    : t.awaiting}
              </span>
              {(view.checkout.line_items || []).map((line) => (
                <p key={line.name} className="commerce-cart__line">
                  <span>
                    {line.quantity} × {line.name}
                  </span>
                  <span>{line.base || line.total}</span>
                </p>
              ))}
              {view.checkout.coupon && (
                <p className="commerce-cart__line commerce-cart__coupon">
                  <span>{t.coupon(view.checkout.coupon.code)}</span>
                  <span>−{view.checkout.coupon.amount}</span>
                </p>
              )}
              <p className="commerce-cart__total">
                <span>{t.total}</span>
                <strong>{view.checkout.total}</strong>
              </p>
              {view.checkout.delivery && (
                <p className="commerce-cart__meta">
                  {view.checkout.arrives_th || view.checkout.delivery.arrives} ·{" "}
                  {view.checkout.delivery.carrier}
                </p>
              )}
              {view.checkout.warranty && (
                <p className="commerce-cart__meta">
                  {view.checkout.warranty_th || view.checkout.warranty}
                </p>
              )}
              {(view.checkout.coupon_attempts || [])
                .filter((attempt) => !attempt.applied)
                .map((attempt, index) => (
                  <p key={`${attempt.code}-${index}`} className="commerce-cart__meta commerce-cart__coupon-rejected">
                    {t.couponRejected(attempt.code, attempt.reason_th ?? "")}
                  </p>
                ))}
              {view.checkout.acp_session_id && (
                <p className="commerce-cart__meta commerce-mono">
                  ACP session {view.checkout.acp_session_id} · {view.checkout.acp_status}
                </p>
              )}
            </div>
          </section>
        )}

        {!!log.length && (
          <section className="commerce-section">
            <h3>{t.protocol}</h3>
            <ul className="commerce-log">
              {log.map((event) => (
                <li key={event.id} className={`commerce-log__row commerce-log__row--${event.kind}`}>
                  <span className="commerce-log__time">{formatTime(event.ts)}</span>
                  {event.kind === "protocol" ? (
                    <span className="commerce-mono">
                      <b>{event.target_name}</b> {event.method} {event.path}{" "}
                      <i className={(event.status || 0) < 400 && event.status ? "ok" : "bad"}>
                        {event.status || event.error}
                      </i>{" "}
                      {event.ms}ms
                    </span>
                  ) : (
                    <span>{event.label_th || event.label}</span>
                  )}
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </aside>
  );
};

export default CommercePanel;
