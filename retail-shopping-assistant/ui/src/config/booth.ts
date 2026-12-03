// SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
// SPDX-License-Identifier: Apache-2.0

/**
 * booth mode: the multi-shop demo, shown entirely in Thai.
 *
 * On by default; VITE_MULTISHOP_DEMO=false restores the original English
 * catalogue storefront. Product, brand and shop names, prices and order IDs
 * are never translated: they are the shops' own data.
 */

export const BOOTH_MODE = import.meta.env.VITE_MULTISHOP_DEMO !== "false";

/** The booth's Thai text, or the storefront's original English. */
export const tr = (en: string, th: string): string => (BOOTH_MODE ? th : en);

/** The assistant's progress lines (sent by the orchestrator in English). */
const PROGRESS_TH: Record<string, string> = {
  "Searching partner shops and comparing offers": "กำลังค้นหาร้านค้าพันธมิตรและเปรียบเทียบข้อเสนอ",
  "Preparing the shop's cart": "กำลังเตรียมตะกร้าที่ร้านค้า",
  "Placing your approved order": "กำลังสั่งซื้อตามที่คุณยืนยัน",
  "Cancelling the unsubmitted checkout": "กำลังยกเลิกการชำระเงินที่ยังไม่ได้ส่ง",
  "Checking your saved coupons": "กำลังตรวจสอบคูปองที่คุณบันทึกไว้",
  "Applying your coupon at the shop": "กำลังใช้คูปองที่ร้านค้า",
  "Writing your reply": "กำลังเขียนคำตอบ",
  "Searching the catalog": "กำลังค้นหาสินค้า",
  "Checking product details": "กำลังตรวจสอบรายละเอียดสินค้า",
  "Looking back at earlier products": "กำลังดูสินค้าที่คุยกันก่อนหน้า",
  "Checking what the store carries": "กำลังตรวจสอบสินค้าในร้าน",
  "Checking your cart": "กำลังตรวจสอบตะกร้าของคุณ",
  "Updating your cart": "กำลังอัปเดตตะกร้าของคุณ",
  "Checking store policies": "กำลังตรวจสอบนโยบายร้าน",
  "Checking availability": "กำลังตรวจสอบสินค้าคงเหลือ",
  "Checking current promotions": "กำลังตรวจสอบโปรโมชัน",
  "Checking the weather forecast": "กำลังตรวจสอบพยากรณ์อากาศ",
};

export const progressText = (label: string): string =>
  BOOTH_MODE ? (PROGRESS_TH[label] ?? label) : label;
